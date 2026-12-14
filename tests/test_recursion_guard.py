"""Direct tests for ``core.services.recursion_guard`` delegation bounds."""
from __future__ import annotations

from core.services import recursion_guard as rg


def test_delegation_hop_allowed_enforces_depth_fanout_and_invalid_inputs():
    assert rg.can_spawn(0, max_depth=0) is False
    assert rg.can_spawn(-1, max_depth=0) is False
    assert rg.fanout_allowed(1, max_fanout=0) is False
    assert rg.fanout_allowed(-1, max_fanout=1) is False

    ok, code, _ = rg.delegation_hop_allowed(remaining_depth=1, used_fanout=0, max_fanout=2)
    assert ok is True and code == ""

    ok_depth, code_depth, _ = rg.delegation_hop_allowed(remaining_depth=0, used_fanout=0, max_fanout=2)
    assert ok_depth is False and code_depth == "MAX_DEPTH_EXCEEDED"

    ok_fan, code_fan, _ = rg.delegation_hop_allowed(remaining_depth=1, used_fanout=2, max_fanout=2)
    assert ok_fan is False and code_fan == "MAX_FANOUT_EXCEEDED"

    ok_bad, code_bad, _ = rg.delegation_hop_allowed(
        remaining_depth=True, used_fanout=0, max_fanout=2  # type: ignore[arg-type]
    )
    assert ok_bad is False and code_bad == "INVALID_DELEGATION_BOUNDS"
