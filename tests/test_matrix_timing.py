"""Real prompt assembly boundaries, without model or live workspace access."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context
import hashlib
import json
from threading import Event
import time

import pytest

from core.services import central_matrix_ensemble as matrix, frame_timing as frame
from core.services.prompt_future_resolution import resolve_future
from core.services.prompt_sections import matrix_voices as voices


def records(capsys):
    return [json.loads(line.split(" ", 1)[1]) for line in capsys.readouterr().err.splitlines()
            if line.startswith("prompt-matrix-timing ")]


def resolve(future, name, timeout=3):
    return resolve_future(future, name, started=time.monotonic(),
                          phase_timeout=lambda *args, **kw: timeout)


def submitter(pool):
    def submit(name, fn, *args, **kwargs):
        assert name == "matrix_observation"
        return pool.submit(copy_context().run, fn, *args, **kwargs)
    return submit


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(matrix, "_LIFECYCLE_PATH", tmp_path / "life.json")
    monkeypatch.setattr(matrix, "_UNBALANCED_PATH", tmp_path / "counts.json")
    monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "PRIVATE-run")
    seen = []

    def builder(cid):
        seen.append(cid)
        if cid == "smith":
            raise ValueError("PRIVATE-error")
        return {"felt": "PRIVATE-signal"}

    ids = [ch["id"] for ch in matrix._CHARACTERS]
    monkeypatch.setattr(matrix, "_SURFACE_BUILDERS",
                        {cid: lambda cid=cid: builder(cid) for cid in ids})
    monkeypatch.setattr(matrix, "_CHARACTERS", [
        {"id": cid, "label": "PRIVATE-" + cid, "check": lambda s: True,
         "behov": lambda s: s["felt"]} for cid in ids
    ])
    return ids, seen


def test_worker_wait_and_render_all_sources_no_extra_reads(isolated, capsys, monkeypatch):
    ids, seen = isolated
    baseline = voices.build_matrix_voices_section_for_prompt()
    assert baseline and len(ids) == len(set(ids)) == 31 and seen == ids
    assert not records(capsys)
    expected = matrix._load_lifecycle()
    matrix._LIFECYCLE_PATH.unlink()
    seen.clear()
    out = []
    with ThreadPoolExecutor(1) as pool, frame.assembly("initial"):
        pending = voices.submit_matrix(submitter(pool))
        voices.build_matrix_voices_section_from_future(pending, resolve, lambda *args: out.append(args))
    assert seen == ids and out == [(6, "matrix ensemble voices", baseline)]
    got = matrix._load_lifecycle()
    for data in (got, expected):
        data.pop("_sidst_aldret")
    assert got == expected
    samples = records(capsys)
    assert len(samples) == 3 and "PRIVATE" not in str(samples)
    observation, wait, render = samples
    assert [r["stage"] for r in samples] == ["observe", "wait", "render"]
    assert len({r["build"] for r in samples}) == 1
    assert observation["queue_ms"] >= 0 and wait["result"] == "ready"
    assert wait["wait_ms"] == wait["wall_ms"]
    assert all(r["phase"] == "initial" and r["run_hash"] ==
               hashlib.sha256(b"PRIVATE-run").hexdigest()[:16] for r in samples)
    for record in samples:
        assert 0 <= record["start_ms"] <= record["end_ms"]
        assert record["wall_ms"] >= 0 and record["cpu_ms"] >= 0
        assert all(wall >= 0 and cpu >= 0 for _, _, wall, cpu, _ in record["calls"])
    calls = observation["calls"]
    assert [label for label, *_ in calls if label.startswith("surface/")] == [
        "surface/" + cid for cid in ids]
    assert [label for label, *_ in calls if label.startswith("need/")] == [
        "need/" + cid for cid in ids if cid != "smith"]
    assert [r[0] for r in calls if not r[-1]] == ["surface/smith"]
    assert {"tick", "render", "read_lifecycle", "write_lifecycle", "read_counts",
            "choose", "mark_shown", "insert"} <= {r[0] for r in render["calls"]}


def test_timeout_never_reobserves_or_renders_late_result(isolated, monkeypatch, capsys):
    started, release = Event(), Event()
    def delayed():
        started.set()
        assert release.wait(5)
        return []
    monkeypatch.setattr(matrix, "_karakterer_med_behov", delayed)
    monkeypatch.setattr("core.services.central_core.central", lambda: None)
    with ThreadPoolExecutor(1) as pool:
        try:
            with frame.assembly("post_tool"):
                pending = voices.submit_matrix(submitter(pool))
                assert started.wait(3)
                voices.build_matrix_voices_section_from_future(pending, lambda f, n: resolve(f, n, 0),
                                         lambda *args: pytest.fail("unexpected render"))
        finally:
            release.set()
        assert pending.result(3) == []
    wait, observation = records(capsys)
    assert wait["result"] == "timeout" and wait["stage"] == "wait"
    assert observation["stage"] == "observe" and wait["build"] == observation["build"]
    assert wait["phase"] == observation["phase"] == "post_tool"
    assert not matrix._LIFECYCLE_PATH.exists()


def test_preserve_exception_identity_and_no_content_on_error(capsys):
    future = Future()
    original = RuntimeError("PRIVATE")
    future.set_exception(original)
    with frame.assembly("delivery"), pytest.raises(RuntimeError) as caught:
        resolve(future, "matrix_observation")
    assert caught.value is original
    samples = records(capsys)
    assert len(samples) == 1 and samples[0]["result"] == "error"
    assert "PRIVATE" not in str(samples)


def test_real_assembly_covers_the_registered_sources(isolated_runtime, capsys, tmp_path, monkeypatch):
    from core.services import central_excess
    for subdir in central_excess._SCAN_DIRS:
        (tmp_path / subdir).mkdir(parents=True, exist_ok=True)
    (tmp_path / "core" / "sample.py").write_text("value = 1\n")
    monkeypatch.setattr(central_excess, "REPO", str(tmp_path))
    monkeypatch.delenv("JARVIS_MATRIX_INVENTORY", raising=False)
    pc = isolated_runtime.prompt_contract
    assembly = pc.build_visible_chat_prompt_assembly(
        provider="deepseek", model="deepseek-flash", user_message="hej", session_id="PRIVATE-session",
    )
    assert assembly
    samples = records(capsys)
    assert len(samples) == 3 and "PRIVATE" not in str(samples)
    observation, wait, render = samples
    assert [r["stage"] for r in samples] == ["observe", "wait", "render"]
    assert wait["result"] == "ready" and render["ok"]
    assert {row[0] for row in observation["calls"] if row[0].startswith("surface/")} == {
        "surface/" + cid for cid in matrix._SURFACE_BUILDERS}
    labels = [row[0] for row in observation["calls"]]
    nested = [label for label in labels if label.startswith(("inventory/", "trinity/"))]
    assert nested == ["inventory/scan", "trinity/hypotheses", "trinity/ledger", "inventory/shared"]
    assert len(labels) - len(nested) <= 65  # 31 pairs plus prepare/admission/await for dejavu
    assert len(json.dumps(observation, separators=(",", ":"))) < 4000


def test_closed_journal_and_no_clock_keep_the_same_prompt(isolated, monkeypatch, capsys):
    def broken(*args, **kwargs):
        raise OSError("closed")
    monkeypatch.setattr(frame, "print", broken, raising=False)
    monkeypatch.setattr(frame, "_clock", lambda: None)
    out = []
    with ThreadPoolExecutor(1) as pool, frame.assembly("initial"):
        pending = voices.submit_matrix(submitter(pool))
        voices.build_matrix_voices_section_from_future(pending, resolve, lambda *args: out.append(args))
    assert isolated[0] == isolated[1] and len(out) == 1 and out[0][2]
    assert not records(capsys)


def test_clocks_keep_queue_worker_and_wait_separate(monkeypatch, capsys):
    from types import SimpleNamespace
    from core.services import matrix_timing as timing, turn_timeline

    clock = [0, 0]
    monkeypatch.setattr(frame, "_clock", lambda: tuple(x * 1_000_000 for x in clock))
    monkeypatch.setattr(turn_timeline, "current_request",
                        lambda: SimpleNamespace(trace_id="PRIVATE-client"))
    def read():
        clock[:] = [36, 7]
        return "PRIVATE-result"

    def finish(timeout):
        assert timeout == 0.125
        clock[:] = [40, 4]
        return "PRIVATE-result"

    with frame.assembly("post_tool"):
        clock[:] = [3, 1]
        submitted = timing.submitted()
        def worker():
            clock[:] = [8, 2]
            with timing.stage("observe", queued=submitted):
                assert timing.measure("surface/neo", read) == "PRIVATE-result"

        with ThreadPoolExecutor(1) as pool:
            pool.submit(copy_context().run, worker).result()
        # A separate thread's CPU clock cannot be subtracted from the worker clock.
        clock[:] = [22, 3]
        assert timing.wait(SimpleNamespace(result=finish), 0.125) == "PRIVATE-result"
    sample, wait = records(capsys)
    assert sample["queue_ms"] == 5 and sample["wall_ms"] == 28 and sample["cpu_ms"] == 5
    assert sample["calls"] == [["surface/neo", 8, 28, 5, True]]
    assert wait["wait_ms"] == 18 and wait["cpu_ms"] == 1
    assert sample["trace_hash"] == wait["trace_hash"] == hashlib.sha256(b"PRIVATE-client").hexdigest()[:16]
    assert "PRIVATE" not in str([sample, wait])
