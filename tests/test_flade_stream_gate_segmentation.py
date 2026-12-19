"""A release decision must not depend on how SSE deltas divide the input."""
from __future__ import annotations

import random

import pytest

from core.services.flade_stream_gate import FladeReleaseGate


VALID = 'Før\n```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```\nEfter'
INVALID = 'Før\n```jarvis-ui\n{"type":"stats","private_sentinel":"HIDDEN",\n```\nEfter'
BARE = 'Før\njarvis-ui {"type":"stats","items":[{"label":"Tal","value":"42"}]}\nEfter'
CODE = 'Før\n```python\nprint("jarvis-ui")\n```\nEfter'


def _render(parts: list[str]) -> str:
    gate = FladeReleaseGate()
    return ''.join(gate.feed(part) for part in parts) + gate.flush()


@pytest.mark.parametrize('content', [VALID, INVALID, BARE, CODE])
def test_every_two_part_boundary_matches_complete_stream(content):
    expected = _render([content])
    for boundary in range(len(content) + 1):
        assert _render([content[:boundary], content[boundary:]]) == expected, boundary
    if content == INVALID:
        assert 'private_sentinel' not in expected
        assert 'HIDDEN' not in expected


@pytest.mark.parametrize('content', [VALID, INVALID, BARE, CODE])
def test_fragmented_deltas_match_complete_stream(content):
    expected = _render([content])
    rng = random.Random(82191464)
    for _ in range(100):
        boundaries = sorted(rng.sample(range(1, len(content)), rng.randint(1, min(30, len(content) - 1))))
        indices = [0, *boundaries, len(content)]
        assert _render([content[a:b] for a, b in zip(indices, indices[1:])]) == expected


def test_oversized_fence_never_releases_discarded_content_at_any_boundary():
    content = 'Før\n```jarvis-ui\n{"large":"' + 'x' * 200 + 'HIDDEN"}\n```\nEfter'
    for boundary in range(len(content) + 1):
        gate = FladeReleaseGate(maks_hold=50)
        output = gate.feed(content[:boundary]) + gate.feed(content[boundary:]) + gate.flush()
        assert 'HIDDEN' not in output, boundary
        assert '"large"' not in output, boundary
        assert output.startswith('Før\n') and output.endswith('\nEfter'), boundary


def test_oversized_bare_block_never_releases_discarded_content_at_any_boundary():
    content = 'Før\njarvis-ui {"large":"' + 'x' * 200 + 'HIDDEN"}\nEfter'
    for boundary in range(len(content) + 1):
        gate = FladeReleaseGate(maks_hold=50)
        output = gate.feed(content[:boundary]) + gate.feed(content[boundary:]) + gate.flush()
        assert 'HIDDEN' not in output, boundary
        assert '"large"' not in output, boundary
        assert output.startswith('Før\n') and output.endswith('\nEfter'), boundary
