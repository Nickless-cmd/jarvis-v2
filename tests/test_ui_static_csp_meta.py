"""Web-widgetporten kan ikke laese HTTP-headere — HTML-svaret skal baere CSP'en som meta."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.ui_static import DeskUiFiles


def _klient(tmp_path):
    (tmp_path / "index.html").write_text(
        "<!doctype html>\n<html lang=\"da\">\n  <head>\n    <title>x</title>\n  </head>\n  <body></body>\n</html>\n",
        encoding="utf-8",
    )
    app = FastAPI()
    app.mount("/", DeskUiFiles(directory=str(tmp_path), html=True), name="ui")
    return TestClient(app)


def test_html_bar_csp_som_meta_og_header(tmp_path):
    r = _klient(tmp_path).get("/")
    assert r.status_code == 200
    assert '<meta http-equiv="Content-Security-Policy" content="frame-src blob: https://www.youtube-nocookie.com">' in r.text
    assert r.headers["content-security-policy"] == "frame-src blob: https://www.youtube-nocookie.com"


def test_meta_injiceres_ikke_to_gange(tmp_path):
    r = _klient(tmp_path).get("/")
    assert r.text.count('http-equiv="Content-Security-Policy"') == 1


def test_eksisterende_meta_bevares(tmp_path):
    (tmp_path / "index.html").write_text(
        '<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="default-src \'self\'"></head><body></body></html>',
        encoding="utf-8",
    )
    app = FastAPI()
    app.mount("/", DeskUiFiles(directory=str(tmp_path), html=True), name="ui")
    r = TestClient(app).get("/")
    assert 'default-src \'self\'' in r.text
