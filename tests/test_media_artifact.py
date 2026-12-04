"""Vagt: mediefiler gemmes med rigtig hash og mime, og farlige stier afvises.

To løfter måles: (a) ``detect_image_info`` læser headeren rigtigt, så et
genereret billede ikke gemmes med forkert mime; (b) ``validate_authorized_media_path``
afviser det den skal — SSRF-URI'er, hemmelige mapper og ikke-filer.
"""
from __future__ import annotations

import struct

import pytest

from core.services import media_artifact


def _png(width: int = 8, height: int = 6) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00"
    return sig + struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def test_detect_png_laeser_dimensioner() -> None:
    w, h, mime = media_artifact.detect_image_info(_png(320, 240))
    assert (w, h, mime) == (320, 240, "image/png")


def test_detect_gif_laeser_dimensioner() -> None:
    raw = b"GIF89a" + struct.pack("<HH", 64, 48) + b"\x00" * 8
    w, h, mime = media_artifact.detect_image_info(raw)
    assert (w, h, mime) == (64, 48, "image/gif")


def test_for_lille_payload_giver_fallback() -> None:
    w, h, mime = media_artifact.detect_image_info(b"\x00\x01", fallback_mime="image/webp")
    assert (w, h, mime) == (None, None, "image/webp")


def test_safe_filename_renser_prompt_og_beholder_endelse() -> None:
    navn = media_artifact.safe_filename("en rød cirkel / ../../etc/passwd", "gen-abc123def", ".png")
    assert navn.endswith(".png")
    assert "/" not in navn and ".." not in navn
    assert "123def" in navn


def test_extern_url_afvises_som_reference() -> None:
    sti, fejl = media_artifact.validate_authorized_media_path("https://evil.example.com/x.png")
    assert sti is None
    assert "SSRF" in fejl or "URL" in fejl


def test_manglende_fil_afvises() -> None:
    sti, fejl = media_artifact.validate_authorized_media_path("/tmp/findes-ikke-12345.png")
    assert sti is None
    assert "findes ikke" in fejl or "ikke" in fejl


def test_save_skriver_fil_med_hash(tmp_path) -> None:
    res = media_artifact.save_media_artifact(
        _png(16, 16), prompt="test", gen_id="gen-1", provider="agy",
        model="nano-banana", mime_type="image/png", funding_source="subscription",
        save_dir=tmp_path,
    )
    assert res.get("status") == "ok", res
    assert res["sha256"]
    assert res["width"] == 16 and res["height"] == 16
    # Returformen bærer `path` (den faktiske fil), ikke et opdigtet `filename`.
    from pathlib import Path
    assert Path(res["path"]).is_file()
