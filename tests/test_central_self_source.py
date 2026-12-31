"""Isolated checks for optional verified self-report inputs."""

import pytest


def test_preparation_tracks_exact_owner_input_and_changes(monkeypatch, isolated_runtime, tmp_path):
    import json
    from types import SimpleNamespace
    from core.identity import users, workspace_context as wc
    from core.runtime import state_store
    from core.services import assembly_prewarm, central_xproc, forgetting_curve as curve
    from core.services import prompt_assembly_runtime as assembly, visible_stream_gate
    from core.services.prompt_sections import central_self_source as source

    monkeypatch.setattr(source, "_ready", None)
    monkeypatch.setattr(central_xproc, "process_role", lambda: "api")
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setattr(assembly, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="key", workspace="w"))
    monkeypatch.setattr(wc, "current_role", lambda: "owner")
    monkeypatch.setattr(wc, "current_workspace_name", lambda: "w")
    monkeypatch.setattr(wc, "current_user_id", lambda: "key")
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: False)
    path = state_store._path(curve._FIL)

    def write(score):
        path.write_text(json.dumps({"private-key": {"source": "sensitive-source", "decay_score": score},
                                    "telemetry": {"source": "somatic-daemon", "decay_score": 1.0}}))

    write(0.9)
    live = curve.carried_integrity()
    assert live["tracked"] == live["faded"] == 1
    assert source.prepare()
    assert "private-key" not in repr(source._ready) and "sensitive-source" not in repr(source._ready)
    with monkeypatch.context() as m:
        m.setattr(curve, "_load", lambda: pytest.fail("unnecessary JSON decoding"))
        with source.visible():
            assert curve.carried_integrity() == live
            curve.carried_integrity().clear()
            assert curve.carried_integrity() == live
    assert source.current() is None
    with source.visible():
        for name, value in [("current_role", "member"), ("current_user_id", "other"),
                            ("current_workspace_name", "elsewhere")]:
            with monkeypatch.context() as m:
                m.setattr(wc, name, lambda: value)
                assert source.current() is None
        with monkeypatch.context() as m:
            m.setenv("JARVIS_CENTRAL_SELF_REPORT", "0")
            assert source.current() is None
        version = source._ready.version
        write(0.1)
        with monkeypatch.context() as m:
            m.setattr(source, "_version", lambda path: version)
            assert source.current() is None  # exact bytes win even over matching metadata
        assert curve.carried_integrity()["faded"] == 0
        assert source.prepare()
        assert source.current()["integrity"] == 0.9
        write(0.5)
        with monkeypatch.context() as m:
            m.setattr(visible_stream_gate, "visible_streaming", lambda: True)
            assert not source.prepare()
            assert source.current() is None
        with monkeypatch.context() as m:
            original = curve._integrity_from_registry
            def race(reg):
                write(0.2)
                return original(reg)
            m.setattr(curve, "_integrity_from_registry", race)
            assert not source.prepare()
            assert source.current() is None
        assert curve.carried_integrity()["integrity"] == 0.8
        path.unlink()
        assert not source.prepare()
        assert curve.carried_integrity()["tracked"] == 0
