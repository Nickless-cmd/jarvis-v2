"""Vagter for femte bølge af flade-kataloget (19/12-2026).

gnistlinje · tal med retning · tom-tilstand · kilder · næste skridt · dagsorden ·
kortvisning med rute.

Samme krav som de fire foregående bølger: en type der står i renderer og prompt men
IKKE i ``_diagnosticér`` bliver erklæret «død», erstattet af ``_DEGRADERET`` og
fyrer et helt modelkald for at «rette» en flade der var korrekt skrevet.

Hver test måler BÅDE at den gyldige form accepteres OG at den tomme afvises:
en guard der siger ja til alt vogter ingenting.
"""

from __future__ import annotations

import pytest

from core.services.jarvis_ui_guard import _diagnosticér


class TestSparkline:
    def test_en_raekke_med_to_tal_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "sparkline",
            "items": [{"label": "Fart", "values": [1, 2]}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "sparkline", "items": []})
        assert niveau == "død"

    def test_et_enkelt_tal_er_ikke_en_historie(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "sparkline",
            "items": [{"label": "Fart", "values": [1]}],
        })
        assert niveau == "død"

    def test_nan_taeller_ikke_som_tal(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "sparkline",
            "items": [{"label": "Fart", "values": [1, float("nan")]}],
        })
        assert niveau == "død"

    def test_mere_end_seks_items_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "sparkline",
            "items": [{"label": f"r{i}", "values": [1, 2]} for i in range(7)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestStatdelta:
    def test_et_tal_med_delta_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "statdelta",
            "items": [{"label": "Brug", "value": "1.234", "delta": "+4,2 %", "direction": "up"}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "statdelta", "items": []})
        assert niveau == "død"

    def test_item_uden_value_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "statdelta", "items": [{"label": "Brug"}]})
        assert niveau == "død"

    def test_ukendt_direction_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "statdelta",
            "items": [{"label": "Brug", "value": "1", "direction": "op"}],
        })
        assert niveau == "delvis"
        assert any("direction" in f for f in fejl)

    def test_tal_som_value_er_gyldigt(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "statdelta",
            "items": [{"label": "Brug", "value": 42}],
        })
        assert niveau == "ok", fejl


class TestEmptystate:
    def test_tekst_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "emptystate", "body": "Ingen rækker endnu"})
        assert niveau == "ok", fejl

    def test_loading_uden_tekst_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "emptystate", "loading": True})
        assert niveau == "død"

    def test_helt_tom_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "emptystate"})
        assert niveau == "død"


class TestCitation:
    def test_en_kilde_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "citation",
            "items": [{"source": "surface_tools.py", "quote": "Reglen"}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "citation", "items": []})
        assert niveau == "død"

    def test_kilde_uden_source_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "citation", "items": [{"quote": "Noget"}]})
        assert niveau == "død"

    def test_mere_end_tolv_kilder_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "citation",
            "items": [{"source": f"s{i}"} for i in range(13)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestFollowup:
    def test_et_forslag_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "followup",
            "items": [{"label": "Kør testen", "prompt": "Kør testen"}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "followup", "items": []})
        assert niveau == "død"

    def test_manglende_prompt_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "followup", "items": [{"label": "Kør"}]})
        assert niveau == "død"

    def test_mere_end_seks_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "followup",
            "items": [{"label": f"f{i}", "prompt": f"p{i}"} for i in range(7)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestAgenda:
    def test_en_aftale_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "agenda",
            "items": [{"time": "09:30", "title": "Møde"}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "agenda", "items": []})
        assert niveau == "død"

    def test_uden_klokkeslaet_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "agenda", "items": [{"title": "Møde"}]})
        assert niveau == "død"

    def test_mere_end_tolv_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "agenda",
            "items": [{"time": "09:00", "title": f"m{i}"} for i in range(13)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestMapview:
    def test_to_punkter_med_koordinater_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "mapview",
            "points": [
                {"label": "Her", "latitude": 55.6, "longitude": 12.5},
                {"label": "Der", "latitude": 56.15, "longitude": 10.2},
            ],
            "route": ["Her", "Der"],
        })
        assert niveau == "ok", fejl

    def test_uden_points_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "mapview", "points": []})
        assert niveau == "død"

    def test_adresse_uden_koordinater_er_doed(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "mapview",
            "points": [{"label": "Her", "address": "København"}],
        })
        assert niveau == "død"

    def test_rute_der_peger_paa_ukendt_punkt_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "mapview",
            "points": [
                {"label": "Her", "latitude": 55.6, "longitude": 12.5},
                {"label": "Der", "latitude": 56.15, "longitude": 10.2},
            ],
            "route": ["Her", "Tredje"],
        })
        assert niveau == "delvis"
        assert any("rute" in f for f in fejl)

    def test_mere_end_otte_punkter_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "mapview",
            "points": [{"label": f"p{i}", "latitude": 55.0 + i, "longitude": 12.0} for i in range(9)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)
