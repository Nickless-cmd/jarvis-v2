"""Vagter for tredje bølge af flade-kataloget (19/12-2026): gauge · heatmap · board.

Samme krav som de to foregående bølger: en type der står i renderer og prompt men
IKKE i ``_diagnosticér`` bliver erklæret «død», erstattet af ``_DEGRADERET`` og
fyrer et helt modelkald for at «rette» en flade der var korrekt skrevet.

Hver test måler BÅDE at den gyldige form accepteres OG at den tomme afvises:
en guard der siger ja til alt vogter ingenting.
"""

from __future__ import annotations

import pytest

from core.services.jarvis_ui_guard import _diagnosticér


class TestGauge:
    def test_et_maal_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "gauge",
            "items": [{"label": "Ugen", "value": 79, "max": 100}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "gauge", "items": []})
        assert niveau == "død"

    def test_nan_og_infinity_taeller_ikke_som_tal(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "gauge",
            "items": [{"label": "Ugen", "value": float("nan"), "max": 100}],
        })
        assert niveau == "død"

    def test_max_nul_er_ulovligt(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "gauge",
            "items": [{"label": "Ugen", "value": 1, "max": 0}],
        })
        assert niveau == "død"
        assert any("max" in f for f in fejl)

    def test_mere_end_fire_gauges_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "gauge",
            "items": [{"label": f"g{i}", "value": 1, "max": 10} for i in range(5)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestHeatmap:
    def test_en_raekke_med_tal_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "heatmap",
            "xLabels": ["00", "06"],
            "rows": [{"label": "man", "values": [10, 40]}],
        })
        assert niveau == "ok", fejl

    def test_null_i_en_celle_er_gyldig_tom(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "heatmap",
            "rows": [{"label": "man", "values": [10, None]}],
        })
        assert niveau == "ok", fejl

    def test_uden_raekker_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "heatmap", "rows": []})
        assert niveau == "død"

    def test_raekke_uden_gyldige_tal_er_doed(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "heatmap",
            "rows": [{"label": "man", "values": [None, None]}],
        })
        assert niveau == "død"

    def test_raekke_uden_label_er_doed(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "heatmap",
            "rows": [{"values": [10, 40]}],
        })
        assert niveau == "død"


class TestBoard:
    def test_tre_kolonner_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "board",
            "columns": [
                {"label": "paused", "items": [{"title": "A"}]},
                {"label": "failed", "items": [{"title": "B"}]},
                {"label": "pending", "items": [{"title": "C"}]},
            ],
        })
        assert niveau == "ok", fejl

    def test_uden_kolonner_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "board", "columns": []})
        assert niveau == "død"

    def test_post_uden_title_er_doed_naar_ingen_andre_er_gyldige(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "board",
            "columns": [{"label": "paused", "items": [{"detail": "x"}]}],
        })
        assert niveau == "død"

    def test_kolonne_uden_label_er_doed(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "board",
            "columns": [{"items": [{"title": "A"}]}],
        })
        assert niveau == "død"

    def test_tom_kanban_kolonne_er_lovlig(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "board",
            "columns": [
                {"label": "paused", "items": [{"title": "A"}]},
                {"label": "failed", "items": []},
            ],
        })
        assert niveau == "ok", fejl
