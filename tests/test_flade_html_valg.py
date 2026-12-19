"""HTML selection degrades safely while its client network boundary is unavailable."""

from __future__ import annotations

from core.services.chat_response_policy import decide_surface
from core.tools.surface_tools import SURFACE_TOOL_DEFINITIONS, _exec_vaelg_flade

FRAGMENT = (
    "<style>.k{display:grid;grid-template-columns:1fr 1fr;gap:8px}"
    ".k div{padding:6px;border-radius:6px;background:#eee}</style>"
    "<div class='k'><div>a</div><div>b</div></div>"
)


def _vaelg_flade_schema() -> dict:
    for d in SURFACE_TOOL_DEFINITIONS:
        if d.get("function", {}).get("name") == "vaelg_flade":
            return d
    raise AssertionError("vaelg_flade findes ikke i værktøjsskemaet")


def test_html_staar_i_vaelg_flade_enum() -> None:
    """Uden 'html' i enummen kan modellen ikke engang udtrykke valget."""
    enum = _vaelg_flade_schema()["function"]["parameters"]["properties"]["opgave"]["enum"]
    assert "html" in enum, enum


def test_porten_vaelger_html_naar_fragmentet_foelger_med() -> None:
    dom = decide_surface("html", item_count=1)
    assert dom["flade"] == "html", dom
    assert dom["navn"] == "html-flade", dom


def test_html_uden_fragment_er_prosa() -> None:
    """En tom ramme er værre end prosa — porten skal sige hvorfor."""
    dom = decide_surface("html", item_count=0)
    assert dom["flade"] is None, dom
    assert "fragment" in str(dom["reason"]), dom


def test_exec_vaelg_flade_giver_sikker_prosa_naar_html_er_utilgaengelig() -> None:
    ud = _exec_vaelg_flade(
        {"opgave": "html", "indhold": {"title": "Test", "html": FRAGMENT}}
    )
    assert ud['status'] == 'ok'
    assert ud['valg'] == 'prosa' and ud['flade'] is None
    assert 'midlertidigt utilgængelig' in ud['text']
    assert FRAGMENT not in repr(ud) and 'blok' not in ud


def test_exec_uden_fragment_giver_prosa_med_grund() -> None:
    """Uden fragment må valget ikke blive en tom flade."""
    ud = _exec_vaelg_flade({"opgave": "html"})
    assert ud["status"] == "ok", ud
    assert ud["valg"] == "prosa", ud
    assert ud["flade"] is None, ud
    assert "fragment" in ud["text"], ud["text"]


def test_exec_tomt_fragment_giver_prosa() -> None:
    """Et hvidt fragment er ikke et fragment."""
    ud = _exec_vaelg_flade({"opgave": "html", "indhold": {"html": "   "}})
    assert ud["valg"] == "prosa", ud
    assert ud["flade"] is None, ud


def test_exec_gal_payload_vaelter_ikke_turen() -> None:
    """`indhold` der ikke er et objekt må give prosa, ikke en undtagelse."""
    ud = _exec_vaelg_flade({"opgave": "html", "indhold": "ikke-et-objekt"})
    assert ud["status"] == "ok", ud
    assert ud["valg"] == "prosa", ud


def test_de_andre_flader_er_uaendrede() -> None:
    """Berigelsen må ikke flytte de valg der allerede virkede."""
    assert decide_surface("adjust", item_count=1)["flade"] == "scene"
    assert decide_surface("compare", item_count=3, shared_dimensions=2)["flade"] == "comparison"
    assert decide_surface("numbers")["vaerktoej"] == "vis_graf"
