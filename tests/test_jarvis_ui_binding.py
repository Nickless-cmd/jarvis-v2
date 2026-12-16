"""Tests for jarvis_ui_binding — reference binding before validation."""
from __future__ import annotations

import json

from core.services import jarvis_ui_binding as jub


def test_oversaet_bind_fejl_rewrites_nodepath():
    fejl = "binding: nodePath=$.a.b; grund=x"
    out = jub._oversaet_bind_fejl(fejl)
    assert "nodePath=$.a; property=b;" in out


def test_oversaet_bind_fejl_passthrough_without_match():
    assert jub._oversaet_bind_fejl("noget andet") == "noget andet"


def test_bind_refs_no_refs_returns_unchanged():
    tekst = json.dumps({"type": "text", "text": "hej"})
    bundet, fejl = jub._bind_refs(tekst, tool_results={}, run_id="r1")
    assert fejl == []
    assert json.loads(bundet) == {"type": "text", "text": "hej"}


def test_bind_refs_resolves_simple_ref():
    tekst = json.dumps({"type": "text", "text": "{ref:tool.x}"})
    bundet, fejl = jub._bind_refs(tekst, tool_results={"tool": {"x": "værdi"}}, run_id="r1")
    assert fejl == []
    assert json.loads(bundet)["text"] == "værdi"


def test_bind_refs_reports_missing_tool_result():
    tekst = json.dumps({"type": "text", "text": "{ref:tool.x}"})
    bundet, fejl = jub._bind_refs(tekst, tool_results={}, run_id="r1")
    assert fejl and "findes ikke" in fejl[0]


def test_bind_refs_reports_bad_path():
    tekst = json.dumps({"type": "text", "text": "{ref:tool.nope}"})
    bundet, fejl = jub._bind_refs(tekst, tool_results={"tool": {"x": 1}}, run_id="r1")
    assert fejl and "stien findes ikke" in fejl[0]


def test_bind_refs_rejects_non_scalar():
    tekst = json.dumps({"type": "text", "text": "{ref:tool.x}"})
    bundet, fejl = jub._bind_refs(tekst, tool_results={"tool": {"x": {"a": 1}}}, run_id="r1")
    assert fejl and "ikke en skalar" in fejl[0]
