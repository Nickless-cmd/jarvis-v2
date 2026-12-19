"""Vagter for syvende bølge af flade-kataloget (19/12-2026).

De to medie-widgets der blev udskudt i sjette bølge: lottie og youtube.

Samme krav som de seks foregående bølger: en type der står i renderer og prompt
men IKKE i ``_diagnosticér`` bliver erklæret «død», erstattet af ``_DEGRADERET``
og fyrer et helt modelkald for at «rette» en flade der var korrekt skrevet.

Hver test måler BÅDE at den gyldige form accepteres OG at den tomme afvises:
en guard der siger ja til alt vogter ingenting.

For youtube er allowlisten det bærende: kun et 11-tegns video-id, aldrig en
fri URL. Testen måler at en URL i ``video_id`` afvises — ellers ville
«allowlisten» være dekoration.
"""

from __future__ import annotations

from core.services.jarvis_ui_guard import _diagnosticér


class TestLottie:
    def test_en_relativ_sti_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "lottie", "src": "/animationer/x.json"})
        assert niveau == "ok", fejl

    def test_en_https_kilde_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "lottie", "src": "https://eksempel.dk/x.json"})
        assert niveau == "ok", fejl

    def test_uden_src_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "lottie", "title": "Animation"})
        assert niveau == "død"

    def test_http_og_file_og_javascript_afvises(self) -> None:
        for src in (
            "http://eksempel.dk/x.json",
            "file:///etc/passwd",
            "javascript:alert(1)",
            "data:image/svg+xml;base64,AAAA",
        ):
            niveau, _ = _diagnosticér({"type": "lottie", "src": src})
            assert niveau == "død", src

    def test_for_lang_src_er_delvis(self) -> None:
        niveau, fejl = _diagnosticér({"type": "lottie", "src": "/" + "a" * 2500})
        assert niveau == "delvis"
        assert any("lottie src" in f for f in fejl)


class TestYoutube:
    def test_et_gyldigt_video_id_er_ok(self) -> None:
        niveau, fejl = _diagnosticér({"type": "youtube", "video_id": "dQw4w9WgXcQ"})
        assert niveau == "ok", fejl

    def test_uden_video_id_er_den_doed(self) -> None:
        niveau, _ = _diagnosticér({"type": "youtube", "title": "Video"})
        assert niveau == "død"

    def test_en_fri_url_som_video_id_afvises(self) -> None:
        # Allowlisten er det bærende: en URL må ikke kunne snige sig ind.
        for vid in (
            "https://evil.dk/x",
            "javascript:alert(1)",
            "dQw4w9WgXcQ&autoplay=1",
            "dQw4w9WgXc",  # 10 tegn
            "dQw4w9WgXcQQ",  # 12 tegn
        ):
            niveau, _ = _diagnosticér({"type": "youtube", "video_id": vid})
            assert niveau == "død", vid

    def test_video_id_med_gyldige_tegn_er_ok(self) -> None:
        for vid in ("abcDEF123_-", "0123456789A", "___________"):
            niveau, fejl = _diagnosticér({"type": "youtube", "video_id": vid})
            assert niveau == "ok", (vid, fejl)
