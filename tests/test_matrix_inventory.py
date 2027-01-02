"""One source inventory per Matrix observation with both ordinary readers active."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from threading import Barrier, local
from unittest import mock

import pytest

from core.services import central_excess as ex, central_matrix_ensemble as matrix
from core.services.prompt_sections import matrix_voices as voices


@pytest.fixture
def tree(tmp_path, monkeypatch):
    folder = tmp_path / "core" / "services"
    folder.mkdir(parents=True)
    (tmp_path / "apps" / "api").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (folder / "empty.py").touch()
    source = folder / "first.py"
    source.write_bytes(b"a\n" * 8400)
    monkeypatch.setattr(ex, "REPO", str(tmp_path))
    monkeypatch.setattr(ex, "_counts", {})
    monkeypatch.setattr("core.services.central_architect._SPEAK_MIN_PRESSURE", 10)
    monkeypatch.delenv("JARVIS_MATRIX_INVENTORY", raising=False)
    monkeypatch.setattr(matrix, "_CHARACTERS", [
        ch for ch in matrix._CHARACTERS if ch["id"] in {"architect", "redpill"}])
    monkeypatch.setattr("core.runtime.db_central_incidents.list_central_incidents", lambda **kw: [])
    monkeypatch.setattr("core.services.central_dream_action.select_actionable", lambda **kw: [])
    monkeypatch.setattr("core.services.central_merovingian.list_challenges", lambda **kw: [])
    monkeypatch.setattr("core.services.central_redpill._kv_get", lambda *args: {})
    return source


def observe():
    return [(ch["id"], surf, need) for ch, surf, need in voices.observe_matrix()]


def test_two_real_surfaces_one_walk_unchanged_content_and_fresh_next_observation(tree, monkeypatch):
    with mock.patch.object(ex, "_own_py_files", wraps=ex._own_py_files) as walk:
        with monkeypatch.context() as m:
            m.setenv("JARVIS_MATRIX_INVENTORY", "0")
            before = observe()
        assert walk.call_count == 2 and [s[0] for s in before] == ["architect", "redpill"]
        after = observe()
        assert before == after and walk.call_count == 3
        assert after[1][1]["kind"] == "bloat" and "8,400" in after[1][1]["truth"]
        new = tree.with_name("second.py")
        new.write_bytes(b"b\n" * 9100)
        tree.unlink()
        fresh = observe()
        assert walk.call_count == 4 and fresh[0][1]["target"] == "core/services/second.py"
        assert "9,100" in fresh[1][1]["truth"]
        new.unlink()
        assert observe() == [] and walk.call_count == 5


def test_only_the_files_are_shared_and_results_cannot_mutate_each_other(tree, monkeypatch):
    seen = []
    def intervening():
        seen.append(1)
        return [{"id": n, "cluster": "c", "nerve": "n", "message": "m"} for n in range(10)]
    monkeypatch.setattr("core.runtime.db_central_incidents.list_central_incidents", lambda **kw: intervening())
    with ex.matrix_inventory():
        one = ex.build_excess_surface()
        one["worst_files"][0]["lines"] = 99999
        assert ex.build_excess_surface()["worst_files"][0]["lines"] == 8400
    data = observe()
    assert seen == [1] and data[1][1]["kind"] == "incident" and data[1][1]["blue_streak"] == 0


@pytest.mark.parametrize("reason", ["read", "changed", "listing", "stat", "exception"])
def test_failed_or_unstable_first_pass_does_not_hide_the_second_read(tree, monkeypatch, reason):
    original_read, original_stamp, original_walk = ex._line_count, ex._file_stamp, ex.os.walk
    calls = []
    def read(path):
        value = original_read(path)
        if path == str(tree) and not calls and reason in {"read", "changed", "exception"}:
            calls.append(1)
            if reason == "exception":
                raise OSError()
            if reason == "read":
                return 0
            tree.write_bytes(b"x\n" * 9300)
        return value
    def stamp(path):
        if path == str(tree) and not calls and reason == "stat":
            calls.append(1)
            return None
        return original_stamp(path)
    def walk(path, **kw):
        if not calls and reason == "listing":
            calls.append(1)
            kw["onerror"](OSError())
            return iter(())
        return original_walk(path, **kw)
    monkeypatch.setattr(ex, "_line_count", read)
    monkeypatch.setattr(ex, "_file_stamp", stamp)
    monkeypatch.setattr(ex.os, "walk", walk)
    with mock.patch.object(ex, "_own_py_files", wraps=ex._own_py_files) as walks:
        out = observe()
    assert calls == [1] and walks.call_count == 2
    assert out[-1][0] == "redpill"
    assert ("9,300" if reason == "changed" else "8,400") in out[-1][1]["truth"]


def test_two_concurrent_observations_and_copied_context_never_reuse_the_other_inventory(tree, monkeypatch):
    other = tree.with_name("second.py")
    other.write_bytes(b"x\n" * 9700)
    worker = local()
    barrier = Barrier(2, timeout=5)

    def files(*a, **k):
        barrier.wait()
        worker.count += 1
        return [str(worker.path)]

    def run(path):
        worker.path, worker.count = path, 0
        data = observe()
        return worker.count, data[0][1]["target"], data[1][1]["truth"]
    with monkeypatch.context() as m:
        m.setattr(ex, "_own_py_files", files)
        with ThreadPoolExecutor(2) as pool:
            result = list(pool.map(run, [tree, other]))
    for (count, target, truth), path in zip(result, [tree, other]):
        assert count == 1 and path.name in target and path.name in truth
    with pytest.raises(RuntimeError):
        with ex.matrix_inventory():
            assert ex.build_excess_surface()["worst_files"][0]["lines"] == 9700
            saved = copy_context()
            raise RuntimeError()
    other.unlink()
    assert saved.run(ex.build_excess_surface)["worst_files"][0]["lines"] == 8400
    assert ex.build_excess_surface()["worst_files"][0]["lines"] == 8400
