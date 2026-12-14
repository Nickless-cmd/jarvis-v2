"""Outcome persistence must remain optional for tool execution."""
from core.tools.tool_outcome_recording import _record_tool_outcome_memory


def test_outcome_store_failure_cannot_escape_into_tool_dispatch(monkeypatch):
    def unavailable(**kwargs):
        raise OSError('outcome storage unavailable')
    monkeypatch.setattr('core.services.tool_outcome_memory.record_tool_outcome_memory', unavailable)
    _record_tool_outcome_memory('read_file', {'path': 'example'}, {'status': 'ok'}, mode='tool')


def test_legacy_dispatch_import_is_preserved():
    from core.tools import simple_tools
    assert simple_tools._record_tool_outcome_memory is _record_tool_outcome_memory
