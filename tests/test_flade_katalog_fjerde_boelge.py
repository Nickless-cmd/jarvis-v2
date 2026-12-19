"""Vagter for fjerde bølge af flade-kataloget (19/12-2026).

tjekliste · søgetabel · kalendergitter · netværksgraf · kort med flere punkter.

Samme krav som de tre foregående bølger: en type der står i renderer og prompt men
IKKE i ``_diagnosticér`` bliver erklæret «død», erstattet af ``_DEGRADERET`` og
fyrer et helt modelkald for at «rette» en flade der var korrekt skrevet.

Hver test måler BÅDE at den gyldige form accepteres OG at den tomme afvises:
en guard der siger ja til alt vogter ingenting.
"""

from __future__ import annotations

import pytest

from core.services.jarvis_ui_guard import _diagnosticér


class TestChecklist:
    def test_et_punkt_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "checklist",
            "items": [{"label": "Punkt A", "checked": True}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "checklist", "items": []})
        assert niveau == "død"

    def test_punkt_uden_label_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "checklist", "items": [{"checked": True}]})
        assert niveau == "død"

    def test_mere_end_tolv_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "checklist",
            "items": [{"label": f"p{i}"} for i in range(13)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestSearchtable:
    def test_to_raekker_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "searchtable",
            "columns": ["Navn", "Tal"],
            "rows": [["a", "1"], ["b", "2"]],
        })
        assert niveau == "ok", fejl

    def test_uden_kolonner_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "searchtable", "columns": [], "rows": [["a"]]})
        assert niveau == "død"

    def test_uden_raekker_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "searchtable", "columns": ["A"], "rows": []})
        assert niveau == "død"

    def test_forkert_celle_antal_er_doed(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "searchtable",
            "columns": ["A", "B"],
            "rows": [["kun én"]],
        })
        assert niveau == "død"

    def test_mere_end_tolv_kolonner_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "searchtable",
            "columns": [f"k{i}" for i in range(13)],
            "rows": [[f"v{i}" for i in range(13)]],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestCalendar:
    def test_gyldig_maaned_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "calendar",
            "year": 2026,
            "month": 12,
            "marks": [{"day": 19, "label": "Release"}],
        })
        assert niveau == "ok", fejl

    def test_uden_marks_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "calendar", "year": 2026, "month": 1})
        assert niveau == "ok", fejl

    def test_ugyldig_maaned_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "calendar", "year": 2026, "month": 13})
        assert niveau == "død"

    def test_ugyldigt_aar_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "calendar", "year": 1800, "month": 1})
        assert niveau == "død"

    def test_dag_uden_for_interval_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "calendar",
            "year": 2026,
            "month": 1,
            "marks": [{"day": 32}],
        })
        assert niveau == "delvis"
        assert any("day" in f for f in fejl)


class TestNetwork:
    def test_to_noder_og_en_kant_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "network",
            "nodes": [{"id": "api"}, {"id": "db"}],
            "edges": [{"from": "api", "to": "db"}],
        })
        assert niveau == "ok", fejl

    def test_uden_noder_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "network", "nodes": [], "edges": []})
        assert niveau == "død"

    def test_node_uden_id_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "network", "nodes": [{"label": "x"}]})
        assert niveau == "død"

    def test_kant_til_ukendt_id_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "network",
            "nodes": [{"id": "api"}],
            "edges": [{"from": "api", "to": "findes-ikke"}],
        })
        assert niveau == "delvis"
        assert any("ikke findes" in f for f in fejl)

    def test_dobbelt_id_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "network",
            "nodes": [{"id": "api"}, {"id": "api"}],
        })
        assert niveau == "delvis"
        assert any("gentager" in f for f in fejl)


class TestMap:
    def test_to_punkter_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "map",
            "points": [
                {"label": "Her", "address": "København"},
                {"label": "Der", "latitude": 56.1, "longitude": 10.2},
            ],
        })
        assert niveau == "ok", fejl

    def test_uden_points_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "map", "points": []})
        assert niveau == "død"

    def test_punkt_uden_adresse_og_koordinater_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "map", "points": [{"label": "Her"}]})
        assert niveau == "død"

    def test_ugyldig_breddegrad_er_doed(self) -> None:
        niveau, _ = _diagnosticér({
            "type": "map",
            "points": [{"label": "Her", "latitude": 120, "longitude": 10}],
        })
        assert niveau == "død"

    def test_mere_end_otte_punkter_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "map",
            "points": [{"label": f"p{i}", "address": "x"} for i in range(9)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)
