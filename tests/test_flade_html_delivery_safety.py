"""Server-gaten slipper html-fladen ud pakket med CSP (åbnet igen 22/12-2026).

Netværksbarrieren den ventede på — værtens `frame-src`-CSP og Electron's
`will-frame-navigate` — er målt på plads med
`scripts/testing/probe_html_sandbox_navigation.py`.
"""
import json

from core.services.flade_stream_gate import FladeReleaseGate


def fence(value):
    return '```jarvis-ui\n' + json.dumps(value, ensure_ascii=False) + '\n```'


def test_html_surface_is_released_packed_with_csp():
    value = {'type': 'html', 'html': '<script>example()</script>'}
    payload = 'Before\n' + fence(value) + '\nAfter'
    gate = FladeReleaseGate(fail_closed=True)
    out = gate.feed(payload) + gate.flush()
    assert 'Before' in out and 'After' in out
    assert 'jarvis-ui' in out
    assert "default-src 'none'" in out


def test_dynamic_type_expressions_still_fail_closed():
    from core.services.flade_html_authority import contains_dynamic_type

    assert contains_dynamic_type({'type': '{kind}'})
    assert not contains_dynamic_type({'type': 'html', 'html': '<p>x</p>'})


def test_html_policy_rejects_dynamic_nested_types_and_is_bounded():
    from core.services.flade_html_authority import contains_html_or_dynamic_type
    assert contains_html_or_dynamic_type({'type':'box', 'children':[{'type':'{kind}', 'html':'x'}]})
    assert contains_html_or_dynamic_type({'type':'box', 'children':[{'type':' html ', 'html':'x'}]})
    assert contains_html_or_dynamic_type({'type':'stats', 'data':[0] * 10001})
    assert not contains_html_or_dynamic_type({'type':'callout', 'body':'A code example mentions html'})


def test_html_in_a_markdown_code_example_is_preserved(outer='~~~~'):
    example = outer + 'text\n' + fence({'type':'html','html':'<script>example()</script>'}) + '\n' + outer
    gate = FladeReleaseGate(fail_closed=True)
    assert gate.feed(example) + gate.flush() == example


def test_nested_documents_are_packed_once_in_boxes_and_tabs():
    from core.services.jarvis_ui_guard import normalisér
    from core.services.widget_dokument import er_vores_pakning

    child = {"type": "html", "html": "<p>Example</p>"}
    box = {"type": "box", "children": [child]}
    tabs = {"type": "tabs", "tabs": [{"label": "A", "children": [child]}, {"label": "B", "children": [box]}]}
    gate = FladeReleaseGate(fail_closed=True)
    released = gate.feed(fence(tabs)) + gate.flush()
    parsed = json.loads(released.split("jarvis-ui", 1)[1].splitlines()[1])
    first, second = parsed["tabs"]
    assert er_vores_pakning(first["children"][0]["html"])
    assert er_vores_pakning(second["children"][0]["children"][0]["html"])
    assert normalisér(released) == released


def test_pack_only_rendered_children_and_keep_the_combined_size_limit():
    from core.services.jarvis_ui_guard import normalisér

    child = {"type": "html", "html": "<p>Example</p>"}
    from core.services.flade_html_authority import pack_surface_documents

    box = {"type": "box", "children": [dict(child)], "data": [dict(child)]}
    assert pack_surface_documents(box, max_chars=20000)
    assert box["data"] == [child]
    assert "default-src" in box["children"][0]["html"]
    assert "Example" not in normalisér(fence({"type": "box", "children": [child] * 16}))
