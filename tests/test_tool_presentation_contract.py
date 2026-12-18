"""Registret er kontrakten: intet værktøjsnavn står hardkodet uden for registret."""
from __future__ import annotations

from dataclasses import replace

import pytest

from core.services import tool_presentation_registry as reg
from core.services.registered_tool_cards import verify_card


def _card(**over):
    card = {'type': 'registered_tool_card', 'version': 1, 'schema': reg.schema_hash(reg.SIDE_TASKS), 'id': 'a' * 32, 'session_id': 's1',
            'run_id': 'visible-' + 'b' * 32, 'tool': 'list_side_tasks', 'text': 'T — pending',
            'proof': 'c' * 64}
    card.update(over)
    return card


def test_a_tool_without_a_descriptor_has_no_projection():
    assert reg.project('some_unregistered_tool', {'status': 'ok', 'items': []}, principal='u1') is None
    assert reg.descriptor('some_unregistered_tool') is None
    assert reg.descriptor(None) is None
    assert reg.descriptor(['list_side_tasks']) is None


def test_a_third_tool_is_registered_without_touching_the_card_module(monkeypatch):
    calls = []

    def projector(raw, *, principal=''):
        calls.append(principal)
        return f"demo — {len(raw['rows'])} rækker"

    demo = reg.Descriptor('demo_tool', 1, 'native_tool_text.v1', 'owner', ('label',), 'rows', projector)
    monkeypatch.setitem(reg.REGISTRY, 'demo_tool', demo)

    out = reg.project('demo_tool', {'status': 'ok', 'rows': [{}, {}]}, principal='u1')

    assert out == 'demo — 2 rækker'
    assert calls == ['u1']


def test_the_envelope_is_checked_before_the_projector_runs(monkeypatch):
    def boom(raw, *, principal=''):
        raise AssertionError('projektoren blev kaldt på en ugyldig konvolut')

    demo = reg.Descriptor('demo_tool', 1, 'native_tool_text.v1', 'owner', ('label',), 'rows', boom)
    monkeypatch.setitem(reg.REGISTRY, 'demo_tool', demo)

    assert reg.project('demo_tool', {'status': 'ok'}, principal='u1') == reg.REFUSAL
    assert reg.project('demo_tool', {'status': 'error', 'rows': []}, principal='u1') == reg.REFUSAL
    assert reg.project('demo_tool', None, principal='u1') == reg.REFUSAL


def test_the_card_version_comes_from_the_descriptor(monkeypatch):
    assert verify_card(_card(version=99), session_id='s1') is False
    monkeypatch.setitem(reg.REGISTRY, 'list_side_tasks', replace(reg.SIDE_TASKS, version=2))
    assert verify_card(_card(version=1), session_id='s1') is False


def test_a_card_for_an_unregistered_tool_is_refused():
    assert verify_card(_card(tool='demo_tool'), session_id='s1') is False
    assert verify_card(_card(tool=['list_side_tasks']), session_id='s1') is False


@pytest.mark.parametrize('tool', sorted(reg.REGISTRY))
def test_every_registered_descriptor_declares_what_the_card_needs(tool):
    d = reg.REGISTRY[tool]
    assert d.tool == tool and isinstance(d.version, int) and d.version >= 1
    assert d.component and d.audience == 'owner'
    assert d.fields and (d.list_key or d.kind == 'outcome') and callable(d.projector)


def test_a_third_tool_gets_its_label_without_touching_the_card_module(monkeypatch):
    demo = reg.Descriptor('demo_tool', 1, 'native_tool_text.v1', 'owner', ('label',), 'rows',
                          lambda raw, *, principal='': 'demo', 'Demo')
    monkeypatch.setitem(reg.REGISTRY, 'demo_tool', demo)
    assert reg.label_for('demo_tool') == 'Demo'
    assert reg.label_for('list_side_tasks') == 'Sideopgaver'
    assert reg.label_for('unregistered') is None


def test_a_descriptor_without_a_label_has_no_card_title(monkeypatch):
    demo = reg.Descriptor('demo_tool', 1, 'native_tool_text.v1', 'owner', ('label',), 'rows',
                          lambda raw, *, principal='': 'demo')
    monkeypatch.setitem(reg.REGISTRY, 'demo_tool', demo)
    assert reg.label_for('demo_tool') is None


@pytest.mark.parametrize('tool', sorted(reg.REGISTRY))
def test_every_registered_descriptor_declares_a_card_title(tool):
    assert isinstance(reg.REGISTRY[tool].label, str) and reg.REGISTRY[tool].label.strip()
