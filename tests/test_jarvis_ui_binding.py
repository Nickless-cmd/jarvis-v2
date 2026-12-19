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


def test_ref_til_andet_runs_tool_id_er_haard_fejl_gennem_normalisér():
    """Matrix 14: run-b's tool_id kan ikke læses fra run-a (via store, ikke tool_results)."""
    from core.services import tool_result_binding_store as store
    from core.services.jarvis_ui_guard import _DEGRADERET, fejl_i_flader, normalisér

    blok = (
        '```jarvis-ui\n{"type":"progress","items":[{"label":"Pris",'
        '"value":"{ref:call-x.data.price}"}]}\n```'
    )
    store.registrer("run-b", "call-x", {"data": {"price": 6.91}})
    try:
        # Positiv kontrol: samme run opløser referencen (testen er ikke grøn af andre grunde).
        assert fejl_i_flader(blok, run_id="run-b") == []
        assert "6.91" in normalisér(blok, run_id="run-b")
        # Andet run: samme tool_id findes kun under run-b -> hård fejl.
        fejl = fejl_i_flader(blok, run_id="run-a")
        ud = normalisér(blok, run_id="run-a")
    finally:
        store._resultater.pop("run-b", None)
    assert fejl and "findes ikke i samme tur" in fejl[0]
    assert "reference={ref:call-x.data.price}" in fejl[0]
    assert _DEGRADERET in ud
    assert "6.91" not in ud
