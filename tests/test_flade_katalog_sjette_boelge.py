"""Vagter for sjette bølge af flade-kataloget (19/12-2026).

DIL's medie- og interaktions-widgets: billede · galleri · ikon · mærkater ·
liste · vendekort · tip · popover.

Samme krav som de fem foregående bølger: en type der står i renderer og prompt
men IKKE i ``_diagnosticér`` bliver erklæret «død», erstattet af
``_DEGRADERET`` og fyrer et helt modelkald for at «rette» en flade der var
korrekt skrevet.

Hver test måler BÅDE at den gyldige form accepteres OG at den tomme afvises:
en guard der siger ja til alt vogter ingenting.
"""

from __future__ import annotations

from core.services.jarvis_ui_guard import _diagnosticér


class TestImage:
    def test_en_relativ_sti_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "image", "src": "/attachments/1.png"})
        assert niveau == "ok", fejl

    def test_en_https_kilde_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "image", "src": "https://eksempel.dk/x.png"})
        assert niveau == "ok", fejl

    def test_uden_src_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "image", "title": "Billede"})
        assert niveau == "død"

    def test_http_og_file_og_javascript_afvises(self) -> None:
        for src in ("http://eksempel.dk/x.png", "file:///etc/passwd", "javascript:alert(1)", "data:image/svg+xml;base64,AAAA"):
            niveau, _ = _diagnosticér({"type": "image", "src": src})
            assert niveau == "død", src


class TestCarousel:
    def test_et_kort_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "carousel",
            "items": [{"label": "Et", "detail": "Første"}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "carousel", "items": []})
        assert niveau == "død"

    def test_kort_uden_label_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "carousel", "items": [{"detail": "Noget"}]})
        assert niveau == "død"

    def test_mere_end_tolv_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "carousel",
            "items": [{"label": f"k{i}"} for i in range(13)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestIcon:
    def test_et_kendt_navn_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "icon", "name": "check"})
        assert niveau == "ok", fejl

    def test_uden_name_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "icon", "label": "Klar"})
        assert niveau == "død"

    def test_et_ukendt_navn_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "icon", "name": "sloth"})
        assert niveau == "død"


class TestBadge:
    def test_en_maerkat_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "badge",
            "items": [{"label": "OK", "tone": "success"}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "badge", "items": []})
        assert niveau == "død"

    def test_ukendt_tone_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "badge",
            "items": [{"label": "OK", "tone": "blaa"}],
        })
        assert niveau == "delvis"
        assert any("tone" in f for f in fejl)

    def test_mere_end_otte_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "badge",
            "items": [{"label": f"m{i}"} for i in range(9)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestList:
    def test_to_punkter_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "list",
            "items": [{"label": "Et"}, {"label": "To", "detail": "Andet"}],
        })
        assert niveau == "ok", fejl

    def test_uden_items_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "list", "items": []})
        assert niveau == "død"

    def test_punkt_uden_label_er_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "list", "items": [{"detail": "Noget"}]})
        assert niveau == "død"

    def test_mere_end_24_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({
            "type": "list",
            "items": [{"label": f"p{i}"} for i in range(25)],
        })
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestFlashcard:
    def test_for_og_bagside_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "flashcard", "front": "Spørgsmål", "back": "Svar"})
        assert niveau == "ok", fejl

    def test_uden_back_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "flashcard", "front": "Spørgsmål"})
        assert niveau == "død"

    def test_helt_tom_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "flashcard"})
        assert niveau == "død"


class TestTooltip:
    def test_etiket_og_tekst_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "tooltip", "label": "Hvad?", "text": "Forklaring"})
        assert niveau == "ok", fejl

    def test_uden_text_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "tooltip", "label": "Hvad?"})
        assert niveau == "død"


class TestPopover:
    def test_etiket_og_krop_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "popover", "label": "Åbn", "body": "Indhold"})
        assert niveau == "ok", fejl

    def test_uden_body_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "popover", "label": "Åbn"})
        assert niveau == "død"


class TestKatalogSynkron:
    """Alle otte typer skal være kendt af både guard og `vaelg_flade`."""

    def test_alle_otte_er_valgbare(self) -> None:
        from core.tools.surface_tools import VALGBARE_FLADER

        for typ in ("image", "carousel", "icon", "badge", "list", "flashcard", "tooltip", "popover"):
            assert typ in VALGBARE_FLADER, typ
