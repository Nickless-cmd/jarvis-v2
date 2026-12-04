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
        _scene(elements=[{"kind": "star", "x": 1, "y": 1, "w": 2, "h": 2}])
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


# --- reaktiv gyldighed (2/12-2026, opfølgning) -------------------------------
#
# Bjørns indvending: guarden målte kun STARTVÆRDIEN. `{effekt * 2}` med
# max=100 giver 80 ved start og 200 da brugeren trækker slideren i bund — en
# gyldig initialtilstand er ikke bevis for en gyldig reaktiv tilstand.
#
# Guarden sampler derfor hele det rum sliderne kan nå (min, max, start og
# mellemtrin) og afviser et element der falder uden for rammen i NOGEN af dem.


def test_udtryk_der_foerst_braekker_ved_max_afvises() -> None:
    """Den målte fejl: gyldig ved 40, sprængt da slideren flyttes.

    Guarden navngiver den FØRSTE tilstand hvor udtrykket falder uden for
    rammen. For `{effekt * 2}` er det 75, ikke 100 — den tidligere tilstand er
    den mest præcise besked, fordi det er der kontrakten brister."""
    niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "rect", "x": 1, "y": 1, "w": "{effekt * 2}", "h": 5}])
    )
    assert niveau == "død", fejl
    assert any("ved effekt=" in f and "ved effekt=40" not in f for f in fejl), fejl


def test_udtryk_gyldigt_i_hele_sliderens_rum_accepteres() -> None:
    """Modstykket: 0,6 × 100 = 60 holder hele vejen, så fladen skal bestå."""
    niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "rect", "x": 1, "y": 1, "w": "{effekt * 0.6}", "h": 5}])
    )
    assert niveau == "ok", fejl


def test_division_med_nul_ved_en_anden_tilstand_afvises() -> None:
    """Ugyldig FØRST under interaktion: ved start er 10/(40-100)+50 = 49,8,
    ved 100 divideres der med nul. Guarden skal finde den tilstand."""
    niveau, fejl = _diagnosticér(
        _scene(
            elements=[
                {"kind": "rect", "x": 1, "y": 1, "w": "{10 / (effekt - 100) + 50}", "h": 5}
            ]
        )
    )
    assert niveau == "død", fejl
    assert any("ved effekt=100" in f for f in fejl), fejl


def test_fejlen_nævner_tilstanden_ikke_kun_startvaerdien() -> None:
    """En fejl uden tilstand er en fejl modellen ikke kan rette: den ser en
    gyldig startværdi og et tal der ikke passer."""
    _niveau, fejl = _diagnosticér(
        _scene(elements=[{"kind": "circle", "x": 1, "y": 1, "r": "{effekt + 30}"}])
    )
    assert any("ved effekt=" in f for f in fejl), fejl


def test_scene_er_samme_projektion_i_stream_og_persistens() -> None:
    """Streamet, vist og persisteret skal være ÉN projektion — også for scene.

    Gaten frigiver gennem samme ``normalisér`` som persistensen, så en scene må
    ikke kunne se anderledes ud live end efter genindlæsning. Fences og JSON
    rammes midt i med syv-tegns bidder.
    """
    import json

    from core.services.flade_stream_gate import FladeReleaseGate

    raa = "```jarvis-ui\n" + json.dumps(_scene(), ensure_ascii=False) + "\n```"
    stream = FladeReleaseGate().feed(raa)
    assert stream == normalisér(raa)
    assert "```jarvis-ui" in stream

    gate = FladeReleaseGate()
    ud = "".join(gate.feed(raa[i:i + 7]) for i in range(0, len(raa), 7)) + gate.flush()
    assert ud == stream
    assert gate.degraderet == 0


# --- Anden skive (4/12-2026): streg/fyld, transform og polygon -------------------
#
# Kontrakten: hver ny nøgle valideres her med samme `_scene_maal` som sampler
# slidernes HELE rum. En nøgle klienten kender men guarden ikke måler er en flade
# der ser rigtig ud og fejler i brug.

def _el(**over):
    el = {"kind": "rect", "x": 10, "y": 10, "w": 20, "h": 20}
    el.update(over)
    return _scene(elements=[el])


def test_nye_noegler_gyldige_accepteres() -> None:
    niveau, fejl = _diagnosticér(
        _el(stroke=2, fill="none", rotation="{effekt * 3.6}", scale="{1 + effekt / 100}")
    )
    assert niveau == "ok", fejl


def test_polygon_gyldig_accepteres() -> None:
    pts = [[10, 10], ["{effekt * 0.8}", 10], [50, "{effekt}"]]
    niveau, fejl = _diagnosticér(_el(kind="polygon", points=pts, rotation=45))
    assert niveau == "ok", fejl


def test_gamle_scener_uden_nye_noegler_er_uaendrede() -> None:
    assert _diagnosticér(_scene())[0] == "ok"


# (a) udtryk der sprænger rammen ved max-slider — ved byggetid
@pytest.mark.parametrize(
    "noegle,vaerdi",
    [("stroke", "{1 + effekt / 10}"), ("rotation", "{effekt * 4}"), ("scale", "{1 + effekt / 20}")],
)
def test_nyt_udtryk_der_spraenger_ved_max_afvises(noegle, vaerdi) -> None:
    """Ved start (40) er alle tre inden for interval (5, 160, 3); først højere op
    i sliderens rum brydes de — guarden melder HVILKEN tilstand der brød."""
    niveau, fejl = _diagnosticér(_el(**{noegle: vaerdi}))
    assert niveau == "død"
    assert any(f"{noegle}:" in f and "ved effekt=" in f for f in fejl), fejl


def test_polygon_punkt_der_spraenger_ved_max_afvises() -> None:
    pts = [[10, 10], ["{effekt * 2}", 10], [50, 50]]  # 80 ved start, 200 ved max
    niveau, fejl = _diagnosticér(_el(kind="polygon", points=pts))
    assert niveau == "død"
    assert any("points[1].x" in f and "ved effekt=" in f for f in fejl), fejl


# (b) element hvis udtryk ikke kan regnes
@pytest.mark.parametrize("noegle", ["stroke", "rotation", "scale"])
def test_nyt_udtryk_der_ikke_kan_regnes_afvises(noegle) -> None:
    niveau, fejl = _diagnosticér(_el(**{noegle: "{effekt * }"}))
    assert niveau == "død"
    assert any(f"{noegle}:" in f and "kan ikke regnes" in f for f in fejl), fejl


def test_polygon_punkt_der_ikke_kan_regnes_afvises() -> None:
    pts = [[10, 10], ["{ukendt}", 10], [50, 50]]
    niveau, fejl = _diagnosticér(_el(kind="polygon", points=pts))
    assert niveau == "død"
    assert any("points[1].x" in f for f in fejl), fejl


# (c) ukendt kind — `group` er bevidst IKKE bygget i denne skive
@pytest.mark.parametrize("art", ["group", "path", "star", ""])
def test_ukendt_kind_afvises_ogsaa_efter_udvidelsen(art) -> None:
    niveau, fejl = _diagnosticér(_el(kind=art))
    assert niveau == "død"
    assert any("ukendt kind" in f for f in fejl)


# (d) ny nøgle uden for sit interval
@pytest.mark.parametrize(
    "noegle,vaerdi",
    [("stroke", 0), ("stroke", 11), ("rotation", 400), ("rotation", -361),
     ("scale", 0), ("scale", 5)],
)
def test_ny_noegle_uden_for_interval_afvises(noegle, vaerdi) -> None:
    niveau, fejl = _diagnosticér(_el(**{noegle: vaerdi}))
    assert niveau == "død"
    assert any(f"{noegle}:" in f and "uden for" in f for f in fejl), fejl


@pytest.mark.parametrize("fyld", ["red", "", 1, "SOLID2"])
def test_ugyldig_fill_afvises(fyld) -> None:
    niveau, fejl = _diagnosticér(_el(fill=fyld))
    assert niveau == "død"
    assert any("fill:" in f for f in fejl), fejl


@pytest.mark.parametrize(
    "pts",
    [None, "1,2 3,4 5,6", [[1, 2], [3, 4]], [[0, 0]] * 13, [[1, 2], [3], [5, 6]],
     [[1, 2], [3, 4], [5, 150]]],
)
def test_polygon_med_ugyldige_points_afvises(pts) -> None:
    niveau, fejl = _diagnosticér(_el(kind="polygon", **({} if pts is None else {"points": pts})))
    assert niveau == "død"
    assert any("point" in f for f in fejl), fejl


def test_et_daarligt_element_goer_ikke_resten_doed() -> None:
    """Delvis, ikke død: de gode elementer overlever det ene med ugyldig rotation."""
    niveau, fejl = _diagnosticér(
        _scene(elements=[
            {"kind": "rect", "x": 1, "y": 1, "w": 5, "h": 5},
            {"kind": "rect", "x": 1, "y": 1, "w": 5, "h": 5, "rotation": 999},
        ])
    )
    assert niveau == "delvis", fejl
