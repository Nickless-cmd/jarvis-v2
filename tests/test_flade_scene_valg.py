"""`scene` skal kunne VÆLGES, ikke kun tegnes (2/12-2026).

MÅLT 2/12-2026: `scene` var fuldt bygget — guard-primitiv, begge klienter, 17
negative tests — og beskrevet grundigt i chat-mode-prompten. Alligevel stod der
NUL scene-blokke i hele `chat_messages`. Årsagen var ikke at modellen valgte
forkert: `decide_surface` kendte kun seks flader og tre værktøjer, så `scene`
kunne ikke returneres af `vaelg_flade` overhovedet. En flade der er beskrevet
men uvalgbar er præcis den teater-form der koster et helt modelkald på at
"rette" noget der aldrig blev valgt.

Testene her værner porten: at `adjust` faktisk giver `scene`, at tærsklen
afviser en scene uden justerbar værdi, og at `vaelg_flade` bygger en blok der
overlever guarden — så et valg også bliver til en flade der kan vises.
"""

from __future__ import annotations

from core.services.chat_response_policy import decide_surface
from core.tools.surface_tools import SURFACE_TOOL_DEFINITIONS, _exec_vaelg_flade


def _vaelg_flade_schema() -> dict:
    for d in SURFACE_TOOL_DEFINITIONS:
        if d.get("function", {}).get("name") == "vaelg_flade":
            return d
    raise AssertionError("vaelg_flade findes ikke i værktøjsskemaet")


def test_adjust_vaelger_scene() -> None:
    """Porten: en justerbar geometri-opgave skal give scene, ikke prosa."""
    dom = decide_surface("adjust", item_count=1)
    assert dom["flade"] == "scene", dom


def test_scene_uden_justerbar_vaerdi_er_prosa() -> None:
    """En scene uden slider er et statisk billede — så er der intet at justere."""
    dom = decide_surface("adjust", item_count=0)
    assert dom["flade"] is None, dom


def test_scene_staar_i_vaelg_flade_enum() -> None:
    """Uden 'adjust' i enummen kan modellen ikke engang udtrykke valget."""
    enum = _vaelg_flade_schema()["function"]["parameters"]["properties"]["opgave"]["enum"]
    assert "adjust" in enum, enum


def test_vaelg_flade_bygger_en_gyldig_scene_blok() -> None:
    """Et valg der ikke bliver til en blok, er et valg uden flade."""
    ud = _exec_vaelg_flade(
        {
            "opgave": "adjust",
            "antal": 1,
            "indhold": {
                "title": "Effekt og varme",
                "fields": [
                    {"kind": "slider", "bind": "effekt", "label": "Effekt",
                     "min": 0, "max": 100, "step": 5, "value": 40}
                ],
                "elements": [
                    {"kind": "rect", "x": 10, "y": 60, "w": "{effekt * 0.8}",
                     "h": "{effekt / 2}", "hue": "{200 + effekt}"},
                    {"kind": "text", "x": 10, "y": 55, "text": "effekt"},
                ],
            },
        }
    )
    assert ud["status"] == "ok", ud
    assert ud["flade"] == "scene", ud
    assert ud.get("blok"), ud
    assert ud["blok"].startswith("```jarvis-ui"), ud["blok"]
    assert '"type": "scene"' in ud["blok"], ud["blok"]


def test_scene_blok_der_sprænger_rammen_afvises() -> None:
    """Guarden sampler hele slider-intervallet; et udtryk der sprænger ved max
    skal afvises, så modellen retter felterne frem for at få en død flade."""
    ud = _exec_vaelg_flade(
        {
            "opgave": "adjust",
            "antal": 1,
            "indhold": {
                "title": "For stor",
                "fields": [
                    {"kind": "slider", "bind": "effekt", "label": "Effekt",
                     "min": 0, "max": 100, "step": 5, "value": 40}
                ],
                # effekt * 2 sprænger 0-100-rammen ved effekt > 50
                "elements": [{"kind": "rect", "x": 0, "y": 0,
                              "w": "{effekt * 2}", "h": 10}],
            },
        }
    )
    assert ud["flade"] == "scene", ud
    # Blokken må ikke være bygget med et ulovligt udtryk
    assert ud.get("blok_fejl") or not ud.get("blok"), ud
