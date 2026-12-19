"""Server gates must not release executable native HTML surfaces."""
import json

import pytest
from core.services.flade_stream_gate import FladeReleaseGate


def fence(value):
    return '```jarvis-ui\n' + json.dumps(value, ensure_ascii=False) + '\n```'


@pytest.mark.parametrize('wrapped', [
    lambda item: item,
    lambda item: {'type':'box', 'children':[{'type':'callout', 'body':'Visible'}, item]},
    lambda item: {'type':'tabs', 'tabs':[{'label':'A','children':[{'type':'callout','body':'Visible'}]}, {'label':'B','children':[item]}]},
])
@pytest.mark.parametrize('structured', [False, True])
def test_html_surfaces_and_nested_html_never_leave_release_gate(wrapped, structured):
    secret = 'PRIVATE-HTML-SENTINEL'
    value = wrapped({'type':'html', 'html':'<script>location.href="http://127.0.0.1/"</script>' + secret})
    payload = 'Before\n' + fence(value) + '\nAfter'
    for cut in range(len(payload) + 1):
        gate = FladeReleaseGate(fail_closed=True, identity_enabled=structured)
        if structured:
            out = ''.join((gate.feed_structured(payload[:cut]).text, gate.feed_structured(payload[cut:]).text, gate.flush_structured().text))
        else:
            out = ''.join((gate.feed(payload[:cut]), gate.feed(payload[cut:]), gate.flush()))
        assert secret not in out and '<script>' not in out
        assert 'Before' in out and 'After' in out


@pytest.mark.parametrize('outer', ['~~~~', '````'])
def test_html_in_a_markdown_code_example_is_preserved(outer):
    example = outer + 'text\n' + fence({'type':'html','html':'<script>example()</script>'}) + '\n' + outer
    for cut in range(len(example) + 1):
        gate = FladeReleaseGate(fail_closed=True)
        assert gate.feed(example[:cut]) + gate.feed(example[cut:]) + gate.flush() == example


def test_html_policy_rejects_dynamic_nested_types_and_is_bounded():
    from core.services.flade_html_authority import contains_html_or_dynamic_type
    assert contains_html_or_dynamic_type({'type':'box', 'children':[{'type':'{kind}', 'html':'x'}]})
    assert contains_html_or_dynamic_type({'type':'box', 'children':[{'type':' html ', 'html':'x'}]})
    assert contains_html_or_dynamic_type({'type':'stats', 'data':[0] * 10001})
    assert not contains_html_or_dynamic_type({'type':'callout', 'body':'A code example mentions html'})


@pytest.mark.parametrize('content', [
    '``` PRIVATE-SENTINEL',
    '```\\nPRIVATE-SENTINEL',
    '\\"``` PRIVATE-SENTINEL',
    'x' * 19000 + '``` PRIVATE-SENTINEL',
    'x' * 21000 + '``` PRIVATE-SENTINEL',
])
def test_backticks_inside_html_json_do_not_close_gate(content):
    value = 'Before\n' + fence({'type':'html', 'html':content}) + '\nAfter'
    # Sample all positions near the embedded fence plus both stream edges;
    # oversized input is tested in fixed-size chunks as well.
    spot = value.index('```', value.index('```jarvis-ui') + len('```jarvis-ui'))
    cuts = set(range(min(100, len(value) + 1))) | set(range(max(0, spot - 5), min(len(value), spot + 25) + 1)) | {len(value)}
    for cut in cuts:
        gate = FladeReleaseGate(fail_closed=True)
        out = gate.feed(value[:cut]) + gate.feed(value[cut:]) + gate.flush()
        assert 'PRIVATE-SENTINEL' not in out
        assert 'Before' in out and 'After' in out
    gate = FladeReleaseGate(fail_closed=True)
    out = ''.join(gate.feed(value[i:i + 73]) for i in range(0, len(value), 73)) + gate.flush()
    assert 'PRIVATE-SENTINEL' not in out
    assert 'Before' in out and 'After' in out



@pytest.mark.parametrize('marker', ['~~~', '~~~~', '````', '`````'])
def test_alternative_native_html_fences_do_not_leave_gate(marker):
    payload = 'Before\n' + marker + 'jarvis-ui\n' + json.dumps({'type':'html', 'html':'ALTERNATE_PRIVATE_SENTINEL'}) + '\n' + marker + '\nAfter'
    for cut in range(len(payload) + 1):
        gate = FladeReleaseGate(fail_closed=True)
        out = gate.feed(payload[:cut]) + gate.feed(payload[cut:]) + gate.flush()
        assert 'ALTERNATE_PRIVATE_SENTINEL' not in out
        assert 'Before' in out and 'After' in out


@pytest.mark.parametrize('char', ['~', '`'])
def test_oversized_ambiguous_alternative_header_does_not_expose_html(char):
    marker = char * 140
    payload = marker + 'jarvis-ui\n' + json.dumps({'type':'html', 'html':'LONG_HEADER_PRIVATE'}) + '\n' + marker
    gate = FladeReleaseGate(fail_closed=True, maks_hold=128)
    out = ''.join(gate.feed(payload[i:i+17]) for i in range(0, len(payload), 17)) + gate.flush()
    assert 'LONG_HEADER_PRIVATE' not in out
    assert len(gate._hold) <= 128


@pytest.mark.parametrize('indent', ['    ', '\t'])
def test_indented_alternative_html_example_is_ordinary_code(indent):
    example = indent + '~~~jarvis-ui\n' + indent + json.dumps({'type':'html','html':'EXAMPLE_CONTENT'}) + '\n' + indent + '~~~'
    for cut in range(len(example) + 1):
        gate = FladeReleaseGate(fail_closed=True)
        assert gate.feed(example[:cut]) + gate.feed(example[cut:]) + gate.flush() == example


@pytest.mark.parametrize('marker', ['~~~', '~~~~', '````', '`````'])
def test_alternative_native_safe_surface_is_released_with_identity(marker):
    payload = marker + 'jarvis-ui\n' + json.dumps({'type':'callout', 'body':'Visible'}) + '\n' + marker
    for cut in range(len(payload) + 1):
        gate = FladeReleaseGate(fail_closed=True, identity_enabled=True)
        parts = [gate.feed_structured(payload[:cut]), gate.feed_structured(payload[cut:]), gate.flush_structured()]
        text = ''.join(part.text for part in parts)
        assert 'Visible' in text and '```jarvis-ui' in text
        assert sum(len(part.surfaces) for part in parts) == 1


@pytest.mark.parametrize('marker', ['~~~', '````'])
@pytest.mark.parametrize('size', [0, 21000])
def test_alternative_marker_in_html_string_never_closes_gate(marker, size):
    body = 'x' * size + marker + ' ALTERNATE_EMBEDDED_SENTINEL'
    payload = marker + 'jarvis-ui\n' + json.dumps({'type':'html','html':body}) + '\n' + marker + '\nAfter'
    gate = FladeReleaseGate(fail_closed=True)
    result = ''.join(gate.feed(payload[i:i+37]) for i in range(0, len(payload), 37)) + gate.flush()
    assert 'ALTERNATE_EMBEDDED_SENTINEL' not in result
    assert 'After' in result


@pytest.mark.parametrize('prefix', ['> ', '- ', '1. ', '> > '])
@pytest.mark.parametrize('marker', ['~~~', '````', '```'])
def test_alternative_native_html_in_container_does_not_leave_gate(prefix, marker):
    payload = prefix + marker + 'jarvis-ui\n' + prefix + json.dumps({'type':'html','html':'QUOTE_PRIVATE_SENTINEL'}) + '\n' + prefix + marker
    for cut in range(len(payload) + 1):
        gate = FladeReleaseGate(fail_closed=True)
        assert 'QUOTE_PRIVATE_SENTINEL' not in gate.feed(payload[:cut]) + gate.feed(payload[cut:]) + gate.flush()


def test_oversized_nested_ambiguous_header_stays_closed():
    marker = '~' * 140
    payload = '> ' + marker + 'jarvis-ui\n> ' + json.dumps({'type':'html','html':'NESTED_LONG_PRIVATE'}) + '\n> ' + marker
    gate = FladeReleaseGate(fail_closed=True, maks_hold=128)
    out = ''.join(gate.feed(payload[i:i+17]) for i in range(0, len(payload), 17)) + gate.flush()
    assert 'NESTED_LONG_PRIVATE' not in out


def test_oversized_ambiguous_header_after_prose_stays_closed():
    marker = '~' * 140
    payload = 'Visible prose\n' + marker + 'jarvis-ui\n' + json.dumps({'type':'html','html':'AFTER_PROSE_PRIVATE'}) + '\n' + marker
    gate = FladeReleaseGate(fail_closed=True, maks_hold=128)
    split = len('Visible prose\n') + len(marker)
    out = gate.feed(payload[:split]) + gate.feed(payload[split:]) + gate.flush()
    assert 'AFTER_PROSE_PRIVATE' not in out
    assert 'Visible prose' in out
