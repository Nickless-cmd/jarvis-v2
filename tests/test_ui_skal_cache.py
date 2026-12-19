"""The app shell updates immediately; only content-hashed build assets are immutable."""
from __future__ import annotations

import pytest

from apps.api.jarvis_api.ui_static import DeskUiFiles, ui_build_dir


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["index.html", "sw.js", "manifest.webmanifest", "assets/plain.js"])
async def test_shell_and_unhashed_files_revalidate(tmp_path, name):
    target = tmp_path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("ok")
    response = await DeskUiFiles(directory=str(tmp_path), html=True).get_response(name, {"type": "http", "method": "GET", "headers": []})
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.asyncio
async def test_only_hashed_assets_are_immutable(tmp_path):
    asset = tmp_path / "assets" / "index-Bf49gQ2Z.js"
    asset.parent.mkdir()
    asset.write_text("ok")
    response = await DeskUiFiles(directory=str(tmp_path), html=True).get_response("assets/index-Bf49gQ2Z.js", {"type": "http", "method": "GET", "headers": []})
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_new_build_wins_and_old_build_is_fallback(tmp_path):
    old = tmp_path / "apps" / "ui" / "dist"
    new = tmp_path / "apps" / "jarvis-desk" / "dist-web"
    old.mkdir(parents=True)
    assert ui_build_dir(tmp_path) == old
    new.mkdir(parents=True)
    assert ui_build_dir(tmp_path) == new


@pytest.mark.asyncio
async def test_304_for_roden_baerer_csp_saa_browseren_ikke_beholder_gammel_politik(tmp_path):
    """304 uden CSP lod browseren beholde den gamle frame-src fra sit cachede 200-svar.

    Maalt 19/12-2026: Bjørns klient fik `GET / -> 304 Not Modified` efter
    CSP-fixet, og 304-svaret manglede Content-Security-Policy — saa
    youtube-iframen blev ved med at vaere blokeret af den gamle politik.
    """
    (tmp_path / "index.html").write_text("<html></html>")
    files = DeskUiFiles(directory=str(tmp_path), html=True)
    foerste = await files.get_response(".", {"type": "http", "method": "GET", "path": "/", "headers": []})
    etag = foerste.headers["etag"]
    andet = await files.get_response(
        ".", {"type": "http", "method": "GET", "path": "/", "headers": [(b"if-none-match", etag.encode())]}
    )
    assert andet.status_code == 304
    assert "youtube-nocookie.com" in andet.headers.get("content-security-policy", "")
