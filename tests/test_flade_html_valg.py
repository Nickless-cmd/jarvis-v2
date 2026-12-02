"""`html` skal kunne VÆLGES, ikke kun beskrives (2/12-2026).

MÅLT 2/12-2026: `html`-typen blev bygget færdig — guard-gren, CSP-pakning,
begge klienter — og beskrevet grundigt i chat-mode-prompten. Alligevel stod der
NUL tegnede html-flader i 202.621 beskeder. Årsagen var ikke at modellen valgte
forkert: `html` stod i ingen af portens tabeller, så `vaelg_flade` kunne ikke
returnere den. En flade der er beskrevet men uvalgbar er samme fejlform som
`scene` havde — den koster et helt modelkald på at «rette» noget der aldrig
blev valgt.

Testene her værner porten: at `html` står i enummen, at et fragment giver
fladen, at et manglende eller tomt fragment giver prosa med en grund, og at
blokken der kommer ud overlever guarden — så et valg også bliver en flade der
kan vises.
"""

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


def test_exec_vaelg_flade_bygger_en_gyldig_html_blok() -> None:
    """Et valg der ikke bliver til en blok, er et valg uden flade."""
    ud = _exec_vaelg_flade(
        {"opgave": "html", "indhold": {"title": "Test", "html": FRAGMENT}}
    )
    assert ud["status"] == "ok", ud
    assert ud["flade"] == "html", ud
    assert ud.get("blok"), ud
    assert ud["blok"].startswith("```jarvis-ui"), ud["blok"]
    assert '"type": "html"' in ud["blok"], ud["blok"]


def test_blokken_baerer_det_pakkede_dokument() -> None:
    """Serveren pakker fragmentet — klienten skal ikke selv pakke noget."""
    ud = _exec_vaelg_flade(
        {"opgave": "html", "indhold": {"title": "Test", "html": FRAGMENT}}
    )
    blok = ud["blok"]
    assert "<!doctype html>" in blok.lower(), blok[:200]
    assert "default-src 'none'" in blok, blok[:400]
    assert "grid-template-columns" in blok, blok[:400]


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
