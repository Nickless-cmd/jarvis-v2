"""Code Mode er fredet: golden request/tool-diff + kildevagt (Chat Mode B+).

Golden-filen ``tests/golden/code_mode_request.json`` blev fanget FØR den første
Chat-ændring (commit 86d70412e). Fejler en test her, har en Chat-ændring rørt
Code — ret Chat-ændringen, opdatér IKKE golden uden at Bjørn har accepteret at
Code Mode må ændres.
"""
from __future__ import annotations

import json

import pytest

from tests.code_mode_golden_capture import GOLDEN_PATH, capture_code_request
from tests.code_mode_source_guard import compute_all


def _golden() -> dict:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def test_code_request_is_byte_identical_to_golden(isolated_runtime, monkeypatch, tmp_path, capsys):
    now = capture_code_request(monkeypatch, tmp_path, capsys)
    golden = _golden()
    assert now["tools_sha256"] == golden["tools_sha256"], "Code tool-schema ændret"
    assert now["tool_names"] == golden["tool_names"], "Code-værktøjssættet ændret"
    assert now["sections"] == golden["sections"], "Code-sektionslisten ændret"
    assert now["system_sha256"] == golden["system_sha256"], "Code systembeskeder ændret"


def test_code_path_source_guard():
    golden = _golden()["code_path_source"]
    now = compute_all()
    assert set(now) == set(golden)
    changed = sorted(k for k in golden if now[k] != golden[k])
    assert not changed, f"Chat-ændring rører Code-scope-stien: {changed}"


def test_code_routing_hint_text_is_frozen():
    from core.tools import tool_scoping as ts

    token = ts.set_tool_scope("code")
    try:
        for message, expected in _golden()["code_routing_hint"].items():
            assert ts.tool_routing_hint(message) == expected
    finally:
        ts.reset_tool_scope(token)


def test_guard_is_not_blind(monkeypatch):
    """Vagten skal faktisk slå ud, når en Code-gren ændres."""
    import core.tools.tool_scoping as ts

    before = compute_all()["toolset:CODE_MODE_TOOLS_BASE"]
    monkeypatch.setattr(ts, "CODE_MODE_TOOLS_BASE", frozenset(set(ts.CODE_MODE_TOOLS_BASE) | {"x"}))
    assert compute_all()["toolset:CODE_MODE_TOOLS_BASE"] != before
