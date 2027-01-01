"""Only an unchanged, fully archived source can bypass the prompt's JSON scan."""
import os

import pytest

from core.runtime import state_store
from core.services import assembly_prewarm, central_xproc, prompt_assembly_runtime, user_hensyn as u


@pytest.fixture
def source(tmp_path, monkeypatch, isolated_runtime):
    from core.services.prompt_sections import central_hensyn_source as index

    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(central_xproc, "process_role", lambda: "api")
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.delenv("JARVIS_ASSEMBLY_INDEX_READS", raising=False)
    monkeypatch.setattr(index, "_ready", None)
    a = u.Hensyn("1", "sprog", "Vælg dansk", "når det passer", levetid=u.VARIG, status=u.STOEJ)
    b = u.Hensyn("2", "tid", "Helt privat", "når jeg beder om det", status=u.UDLOEBET)
    u._save([a, b])
    return index, state_store._path(u._STATE_KEY)


def test_archived_file_skips_decode_but_same_size_rewrite_is_live(source, monkeypatch):
    index, path = source
    before = path.read_bytes()
    assert u.byg_hensyn_sektion() == ""
    assembly_prewarm._wait_and_prepare_inbox(0)
    assert index.archived() and "privat" not in repr(index._ready)
    calls = []
    load = state_store.load_json

    def counted(key, default):
        calls.append(key)
        return load(key, default)

    monkeypatch.setattr(state_store, "load_json", counted)
    assert u.byg_hensyn_sektion() == "" and u._STATE_KEY not in calls
    assert path.read_bytes() == before
    stat = path.stat()
    new = before.replace(b'"stoej"', b'"aktiv"')
    assert new != before and len(new) == len(before)
    path.write_bytes(new)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert not index.archived()
    assert u.byg_hensyn_sektion() == (
        "Hensyn om Bjørn (efterlev dem; grænsen står ved hver linje):\n• Vælg dansk — når det passer"
    )
    assert u._STATE_KEY in calls
    assert [(h.status, h.injiceret) for h in u._load()] == [(u.AKTIV, 1), (u.UDLOEBET, 0)]
    index.prepare()
    assert not index.archived()


def test_never_skip_live_rows_or_use_stale_proof(source, monkeypatch):
    from core.services.visible_stream_gate import visible_stream
    index, path = source
    with visible_stream():
        assert not index.prepare()
    assert index.prepare() and index.archived()
    with monkeypatch.context() as m:
        m.setenv("JARVIS_ASSEMBLY_INDEX_READS", "0")
        assert not index.archived()
    with monkeypatch.context() as m:
        m.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: False)
        assert not index.archived()
    with monkeypatch.context() as m:
        m.setattr(central_xproc, "process_role", lambda: "runtime")
        assert not index.archived()
    old = path.read_bytes()
    with monkeypatch.context() as m:
        m.setattr(index, "_version", lambda info: index._ready.generation)
        m.setattr(index, "_current", lambda *args: True)
        path.write_bytes(old.replace(b'"stoej"', b'"aktiv"'))
        assert not index.archived()
    path.write_bytes(old)
    assert index.prepare()
    other = path.with_suffix(".other")
    path.rename(other)
    path.symlink_to(other)
    assert not index.archived() and not index.prepare()
    path.unlink()
    assert not index.archived() and not index.prepare()


@pytest.mark.parametrize("data", [
    b"oops", b'{"items":[]}', b'{"items":[{"status":"aktiv"}]}',
    b'{"items":[{"status":"stoej"},null]}', b'{"items":[{"status":"ny"}]}',
])
def test_incomplete_or_unknown_sources_defer_to_normal_reader(source, data):
    index, path = source
    assert index.prepare()
    path.write_bytes(data)
    index.prepare()
    assert not index.archived()


def test_prewarming_does_not_spend_last_turn_of_an_active_rule(source, monkeypatch):
    index, path = source
    assert index.prepare()
    rule = u.Hensyn("ny", "sprog", "Vælg dansk", "når det passer",
                    injiceret=u.N_TURE_UDEN_EFFEKT - 1, levetid=u.VARIG)
    u._save([rule])
    before = path.read_bytes()
    expected = "Hensyn om Bjørn (efterlev dem; grænsen står ved hver linje):\n• Vælg dansk — når det passer"
    with monkeypatch.context() as m:
        m.setattr(assembly_prewarm._local, "prewarm_active", True, raising=False)
        assert u.byg_hensyn_sektion() == expected
        assert path.read_bytes() == before
    assert u.byg_hensyn_sektion() == expected
    assert u._load()[0].injiceret == u.N_TURE_UDEN_EFFEKT
    assert u.byg_hensyn_sektion() == ""


def test_replacement_during_verified_read_cannot_hide_active_rule(source, monkeypatch):
    index, path = source
    assert index.prepare()
    old = path.read_bytes()
    digest = index.hashlib.sha256

    def replace_before_return(payload=b"", **kwargs):
        result = digest(payload, **kwargs)
        if payload == old:
            path.write_bytes(payload.replace(b'"stoej"', b'"aktiv"'))
        return result

    monkeypatch.setattr(index.hashlib, "sha256", replace_before_return)
    assert u.byg_hensyn_sektion() == (
        "Hensyn om Bjørn (efterlev dem; grænsen står ved hver linje):\n• Vælg dansk — når det passer"
    )
    assert [r.injiceret for r in u._load()] == [1, 0]
