"""Vagter for `scene` — den første flade med FRI GEOMETRI (2/12-2026).

Baggrunden er målt: guarden havde nul `x`/`y`/`width`/`height`-felter, og den
eneste geometri i rendereren lå hårdkodet inde i `chart`, beregnet fra
datasættet. En flade kunne interpolere tal ind i TEKST, men ikke flytte en form.

`scene` lukker det hul: én slider-state driver tekst, beregning, farve og
placering samtidigt. Testene her måler det som guarden faktisk kan afgøre —
inklusive at et udtryk der ikke kan regnes afvises ved byggetid i stedet for at
fejle tavst i klienten.
"""

from __future__ import annotations

import pytest

from core.services.jarvis_ui_guard import _diagnosticér, normalisér


def _scene(**over):
    data = {
        "type": "scene",
        "title": "Energi i huset",
        "fields": [
            {"kind": "slider", "bind": "effekt", "label": "Effekt", "min": 0, "max": 100, "value": 40},
        ],
        "elements": [
            {"kind": "rect", "x": 10, "y": 20, "w": "{effekt * 0.6}", "h": 12, "hue": 200},
            {"kind": "text", "x": 10, "y": 10, "label": "Effekt: {effekt} W"},
        ],
    }
    data.update(over)
    return data


def test_gyldig_scene_accepteres() -> None:
    niveau, fejl = _diagnosticér(_scene())
    assert niveau == "ok", fejl


def test_scene_uden_slider_er_doed() -> None:
    """Uden en slider er der ingen state at drive formen med — fladen ville se
    interaktiv ud uden at kunne flytte noget."""
    niveau, _ = _diagnosticér(_scene(fields=[]))
    assert niveau == "død"


def test_scene_uden_elementer_er_doed() -> None:
    assert _diagnosticér(_scene(elements=[]))[0] == "død"


def test_ukendt_kind_afvises() -> None:
    niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "polygon", "x": 1, "y": 1, "w": 2, "h": 2}])
    )
    assert niveau == "død"
    assert any("ukendt kind" in f for f in fejl)


def test_udtryk_der_ikke_kan_regnes_afvises() -> None:
    """Den vigtigste vagt: en streng der ikke kan evalueres må ikke passere.

    Uden denne kontrol ville guarden sige «ok» og klienten tegne ingenting —
    præcis den tavse fejl guarden findes for at fange."""
    niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "rect", "x": "{effekt * }", "y": 1, "w": 5, "h": 5}])
    )
    assert niveau == "død"
    assert any("x:" in f for f in fejl)


def test_reference_til_ukendt_navn_afvises() -> None:
    niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "rect", "x": "{ukendt * 2}", "y": 1, "w": 5, "h": 5}])
    )
    assert niveau == "død"


def test_vaerdi_uden_for_rammen_afvises() -> None:
    niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "circle", "x": 150, "y": 20, "r": 5}])
    )
    assert niveau == "død"
    assert any("uden for" in f for f in fejl)


def test_udtryk_der_gaar_uden_for_rammen_afvises() -> None:
    """Et lovligt udtryk kan stadig give en ulovlig værdi — den skal også fanges."""
    niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "rect", "x": 1, "y": 1, "w": "{effekt * 10}", "h": 5}])
    )
    assert niveau == "død"
    assert any("uden for" in f for f in fejl)


def test_text_uden_label_afvises() -> None:
    niveau, _ = _diagnosticér(_scene(elements=[{"kind": "text", "x": 5, "y": 5}]))
    assert niveau == "død"


def test_delvis_scene_bevares() -> None:
    """Ét dårligt element må ikke dræbe de gode — tabet logges som `delvis`."""
    niveau, fejl = _diagnosticér(
        _scene(
            elements=[
                {"kind": "rect", "x": 5, "y": 5, "w": 10, "h": 10},
                {"kind": "polygon", "x": 1, "y": 1},
            ]
        )
    )
    assert niveau == "delvis", fejl


def test_normaliser_bevarer_gyldig_scene() -> None:
    """Guarden må ikke omskrive en korrekt scene — kun afvise en død."""
    tekst = '```jarvis-ui\n' + __import__("json").dumps(_scene(), ensure_ascii=False) + "\n```"
    ud = normalisér(tekst)
    assert "```jarvis-ui" in ud
    assert "polygon" not in ud


def test_normaliser_degraderer_doed_scene() -> None:
    import json

    tekst = '```jarvis-ui\n' + json.dumps(_scene(elements=[]), ensure_ascii=False) + "\n```"
    ud = normalisér(tekst)
    assert "```jarvis-ui" not in ud
