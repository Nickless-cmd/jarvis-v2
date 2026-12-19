"""The unwired archive producer refuses anything without verified chat authority."""
import pytest

from core.services import routine_action_prepare_v2 as prepare_v2

RUN = "visible-" + "a" * 32
BOUND = (RUN, "s1", "call-1", "prepare_routine_archive")


def _patch_scope(monkeypatch, bound=BOUND, scope="chat"):
    from core.services import tool_execution_trace
    from core.tools import tool_scoping
    monkeypatch.setattr(tool_execution_trace, "current_execution_scope", lambda: bound)
    monkeypatch.setattr(tool_scoping, "current_tool_scope", lambda: scope)


def test_requires_an_execution_scope(monkeypatch):
    _patch_scope(monkeypatch, bound=None)
    with pytest.raises(PermissionError, match="action unavailable"):
        prepare_v2.prepare_archive("r1")


def test_requires_the_chat_scope(monkeypatch):
    _patch_scope(monkeypatch, scope="code")
    with pytest.raises(PermissionError, match="action unavailable"):
        prepare_v2.prepare_archive("r1")


def test_requires_a_bounded_routine_id(monkeypatch):
    _patch_scope(monkeypatch)
    for bad in ("", "x" * 201, None):
        with pytest.raises(PermissionError, match="action unavailable"):
            prepare_v2.prepare_archive(bad)


def test_requires_the_named_tool(monkeypatch):
    _patch_scope(monkeypatch, bound=(RUN, "s1", "call-1", "another_tool"))
    with pytest.raises(PermissionError, match="action unavailable"):
        prepare_v2.prepare_archive("r1")


def test_requires_a_visible_run_id(monkeypatch):
    _patch_scope(monkeypatch, bound=("auto-123", "s1", "call-1", "prepare_routine_archive"))
    with pytest.raises(PermissionError, match="action unavailable"):
        prepare_v2.prepare_archive("r1")


def test_requires_a_non_empty_call_id(monkeypatch):
    _patch_scope(monkeypatch, bound=(RUN, "s1", "", "prepare_routine_archive"))
    with pytest.raises(PermissionError, match="action unavailable"):
        prepare_v2.prepare_archive("r1")


def test_non_owner_is_refused(monkeypatch):
    _patch_scope(monkeypatch)
    from core.services import routine_pause_transaction as pause
    monkeypatch.setattr(pause, "_claims", lambda: ("u1", "member", "s1", 0, "w1"))
    with pytest.raises(PermissionError, match="action unavailable"):
        prepare_v2.prepare_archive("r1")
