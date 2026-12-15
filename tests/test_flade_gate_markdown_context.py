"""A code example is not an authoritative rendered surface."""
import random

import pytest

from core.services.flade_stream_gate import FladeReleaseGate


SURFACE = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'


@pytest.mark.parametrize('outer', ['~~~markdown\n' + SURFACE + '\n~~~',
                                  '~~~mark~down\n' + SURFACE + '\n~~~',
                                  '````markdown\n' + SURFACE + '\n````'])
def test_fenced_code_example_never_releases_surface_for_any_split(outer):
    text = 'Før.\n' + outer + '\nEfter.'
    for split in range(len(text) + 1):
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = [gate.feed_structured(text[:split]), gate.feed_structured(text[split:]), gate.flush_structured()]
        assert ''.join(part.text for part in parts) == text, split
        assert not any(part.surfaces for part in parts), split


@pytest.mark.parametrize('marker', ['~~~', '````'])
def test_legacy_gate_preserves_invalid_surface_example_as_code(marker):
    example = marker + 'markdown\n```jarvis-ui\n{invalid example}\n```\n' + marker
    for split in range(len(example) + 1):
        gate = FladeReleaseGate()
        assert gate.feed(example[:split]) + gate.feed(example[split:]) + gate.flush() == example, split


def test_unbounded_fence_header_preserves_text_with_bounded_buffer_and_no_identity():
    gate = FladeReleaseGate(identity_enabled=True, fail_closed=True, maks_hold=128)
    pieces = ['~~~' + 'x' * 100, 'x' * 1000, '\n' + SURFACE + '\n~~~\n']
    parts = []
    for piece in pieces:
        parts.append(gate.feed_structured(piece))
        assert len(gate._hold) <= 128
    parts.append(gate.flush_structured())
    assert ''.join(part.text for part in parts) == ''.join(pieces)
    assert not any(part.surfaces for part in parts)


@pytest.mark.parametrize('marker', ['~~~', '````'])
def test_random_fragmentation_finds_only_surface_after_code_example(marker):
    text = 'Æble\n' + marker + 'markdown\n' + SURFACE + '\n' + marker + '\n' + SURFACE
    for seed in range(100):
        rng = random.Random(seed)
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = []
        pos = 0
        while pos < len(text):
            end = min(len(text), pos + rng.randint(1, 13))
            parts.append(gate.feed_structured(text[pos:end]))
            pos = end
        parts.append(gate.flush_structured())
        assert ''.join(part.text for part in parts) == text, seed
        surfaces = [(part.text[s.start:s.end]) for part in parts for s in part.surfaces]
        assert surfaces == [SURFACE], seed


def test_inline_code_example_is_not_a_surface_for_any_split():
    text = 'Eksempel: ```` ' + SURFACE + ' ```` her.'
    for split in range(len(text) + 1):
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = [gate.feed_structured(text[:split]), gate.feed_structured(text[split:]), gate.flush_structured()]
        assert ''.join(part.text for part in parts) == text, split
        assert not any(part.surfaces for part in parts), split


def test_fragmented_inline_example_then_real_surface():
    text = 'Eksempel: ```` ' + SURFACE + ' ````\n' + SURFACE
    for seed in range(100):
        rng = random.Random(seed)
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = []
        pos = 0
        while pos < len(text):
            end = min(len(text), pos + rng.randint(1, 11))
            parts.append(gate.feed_structured(text[pos:end]))
            pos = end
        parts.append(gate.flush_structured())
        assert ''.join(part.text for part in parts) == text, seed
        assert [part.text[s.start:s.end] for part in parts for s in part.surfaces] == [SURFACE], seed


def test_masted_top_level_fence_is_still_normalized():
    gate = FladeReleaseGate(fail_closed=True)
    raw = 'Før\n```jarvis-ui {"type":"stats","items":[{"label":"Tal","value":"42"}]} ```\nEfter'
    output = gate.feed(raw) + gate.flush()
    assert '```jarvis-ui\n' in output
    assert 'Tal' in output and output.endswith('\nEfter')


def test_escaped_backtick_does_not_hide_later_surface():
    text = 'Bogstavelig \\` markør.\n' + SURFACE
    for split in range(len(text) + 1):
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = [gate.feed_structured(text[:split]), gate.feed_structured(text[split:]), gate.flush_structured()]
        assert ''.join(part.text for part in parts) == text, split
        assert [part.text[s.start:s.end] for part in parts for s in part.surfaces] == [SURFACE], split


def test_unmatched_inline_backtick_does_not_hide_a_later_surface():
    text = 'Umatchet ` kode.\n\n' + SURFACE
    for split in range(len(text) + 1):
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = [gate.feed_structured(text[:split]), gate.feed_structured(text[split:]), gate.flush_structured()]
        assert ''.join(part.text for part in parts) == text, split
        assert [part.text[s.start:s.end] for part in parts for s in part.surfaces] == [SURFACE], split


def test_unmatched_inline_backtick_cannot_release_an_invalid_surface_raw():
    text = 'Umatchet ` kode.\n\n```jarvis-ui\n{invalid}\n```'
    gate = FladeReleaseGate(fail_closed=True)
    output = gate.feed(text) + gate.flush()
    assert '{invalid}' not in output
    assert output.startswith('Umatchet ` kode.\n\n')


def test_fenced_block_interrupts_unmatched_inline_paragraph_at_every_split():
    text = 'Umatchet ` kode.\n' + SURFACE
    for split in range(len(text) + 1):
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = [gate.feed_structured(text[:split]), gate.feed_structured(text[split:]), gate.flush_structured()]
        assert ''.join(part.text for part in parts) == text, split
        assert [part.text[s.start:s.end] for part in parts for s in part.surfaces] == [SURFACE], split


@pytest.mark.parametrize('body', [SURFACE, '```jarvis-ui\n{invalid}\n```'])
@pytest.mark.parametrize('indent', ['    ', '\t', '  \t'])
def test_indented_code_does_not_create_surface_or_change_text(body, indent):
    text = '\n'.join(indent + line for line in body.split('\n'))
    for split in range(len(text) + 1):
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = [gate.feed_structured(text[:split]), gate.feed_structured(text[split:]), gate.flush_structured()]
        assert ''.join(part.text for part in parts) == text, split
        assert not any(part.surfaces for part in parts), split


def test_three_space_fence_is_still_a_surface_and_four_space_example_is_not():
    example = '\n'.join('    ' + line for line in SURFACE.split('\n'))
    real = '   ' + SURFACE
    text = example + '\n\n' + real
    for seed in range(100):
        rng = random.Random(seed)
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = []
        pos = 0
        while pos < len(text):
            end = min(len(text), pos + rng.randint(1, 11))
            parts.append(gate.feed_structured(text[pos:end]))
            pos = end
        parts.append(gate.flush_structured())
        assert ''.join(part.text for part in parts) == text, seed
        assert [part.text[s.start:s.end] for part in parts for s in part.surfaces] == [SURFACE], seed


def test_indented_bare_example_is_not_a_surface_for_any_split():
    text = '    jarvis-ui\n    {"type":"stats","items":[{"label":"Tal","value":"42"}]}'
    for split in range(len(text) + 1):
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        parts = [gate.feed_structured(text[:split]), gate.feed_structured(text[split:]), gate.flush_structured()]
        assert ''.join(part.text for part in parts) == text, split
        assert not any(part.surfaces for part in parts), split
