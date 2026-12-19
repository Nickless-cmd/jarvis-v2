"""Validation or CSP packaging failure must never release a raw surface."""
import json

import pytest


def _fail(*_args, **_kwargs):
    raise RuntimeError("PRIVATE_PACKING_SENTINEL")


def test_html_packaging_failure_is_rejected_by_guard_gate_and_tool(monkeypatch, caplog):
    from core.services import jarvis_ui_guard, widget_dokument
    from core.services.flade_stream_gate import FladeReleaseGate
    from core.tools.surface_tools import _byg_flade_blok

    original = widget_dokument.pak
    calls = 0

    def fail_on_pack(*args, **kwargs):
        nonlocal calls
        calls += 1
        # Validation and diagnosis succeed; actual output packaging fails.
        if calls == 3:
            return _fail()
        return original(*args, **kwargs)

    monkeypatch.setattr(widget_dokument, 'pak', fail_on_pack)
    raw = '```jarvis-ui\n' + json.dumps({'type': 'html', 'html': '<p>fixture</p>'}) + '\n```'
    assert '```jarvis-ui' not in jarvis_ui_guard.normalisér(raw, run_id='test')
    calls = 0
    gate = FladeReleaseGate(run_id='test', fail_closed=True)
    assert '```jarvis-ui' not in gate.feed(raw) + gate.flush()
    calls = 0
    block, error = _byg_flade_blok('html', {'html': '<p>fixture</p>'})
    assert block is None and error
    assert 'PRIVATE_PACKING_SENTINEL' not in caplog.text


@pytest.mark.parametrize('kind,content', [
    ('html', {'html': '<p>fixture</p>'}),
    ('callout', {'title': 'fixture', 'body': 'data'}),
])
def test_tool_rejects_all_types_when_guard_internal_validation_raises(monkeypatch, kind, content):
    from core.services import jarvis_ui_guard
    from core.tools.surface_tools import _byg_flade_blok

    monkeypatch.setattr(jarvis_ui_guard, '_normalisér_indre', _fail)
    block, error = _byg_flade_blok(kind, content)
    assert block is None and error


def test_html_validation_error_does_not_expose_exception(monkeypatch, caplog):
    from core.services import widget_dokument
    from core.tools.surface_tools import _byg_flade_blok

    monkeypatch.setattr(widget_dokument, 'pak', _fail)
    block, error = _byg_flade_blok('html', {'html': '<p>fixture</p>'})
    assert block is None and error
    assert 'PRIVATE_PACKING_SENTINEL' not in error + caplog.text
