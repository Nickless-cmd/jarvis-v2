"""Ægte headless Chromium-måling for acceptrække 37 («stable component references»):
fokus, rulleposition og DOM-node-identitet bevares når besvarelsen opdateres og omordnes.

Produktionens `ChatFlowPresentation` (harness: apps/jarvis-desk/src/flade-row37-proeve.tsx)
køres under vite dev-server. Hver flade har en skyder; noderne mærkes med en expando-egenskab
så identitet kan måles på tværs af React-renders.
"""
from __future__ import annotations

import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

DESK_DIR = Path(__file__).resolve().parent.parent / "apps" / "jarvis-desk"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def vite_url(tmp_path_factory):
    vite_bin = DESK_DIR / "node_modules" / ".bin" / "vite"
    if not vite_bin.exists():
        pytest.skip("apps/jarvis-desk/node_modules/.bin/vite mangler")
    tmp = tmp_path_factory.mktemp("vite_row37")
    cfg = tmp / "vite.row37.config.mjs"
    cfg.write_text(
        f"import base from '{(DESK_DIR / 'vite.config.ts').as_posix()}';\n"
        f"export default (env) => ({{ ...base(env), root: '{DESK_DIR.as_posix()}', cacheDir: '{(tmp / 'c').as_posix()}' }});\n",
        encoding="utf-8",
    )
    port = _free_port()
    proc = subprocess.Popen(
        [str(vite_bin), "--config", str(cfg), "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=str(DESK_DIR), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ, "BROWSER": "none"},
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 30
    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("vite døde: " + (proc.stdout.read().decode("utf-8", "replace") if proc.stdout else ""))
            try:
                with urllib.request.urlopen(f"{base}/flade-row37-proeve.html", timeout=1) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


@pytest.fixture()
def page(vite_url):
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(viewport={"width": 900, "height": 700})
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(f"{vite_url}/flade-row37-proeve.html")
        pg.wait_for_selector("body[data-klar='1']")
        pg.wait_for_selector("label:has-text('Skyder P') input[type=range]", timeout=15000)
        pg.evaluate(
            """() => { document.querySelectorAll('section.native-rich').forEach((a, i) => { a.__maerke = 'M' + i; });
            document.querySelectorAll('input[type=range]').forEach(s => { s.__maerke = s.closest('label').textContent.replace(/\\d+$/, ''); }); }"""
        )
        yield pg
        b.close()


SLIDER = lambda n: f"label:has-text('Skyder {n}') input[type=range]"  # noqa: E731

STATUS_JS = """() => { const r = document.getElementById('rulle'); const a = document.activeElement;
  return { aktiv: a && a.__maerke || null, scrollTop: r.scrollTop, scrollHoejde: r.scrollHeight, klient: r.clientHeight,
           asider: Array.from(document.querySelectorAll('section.native-rich')).map(x => x.__maerke || 'NY'),
           skydere: Array.from(document.querySelectorAll('input[type=range]')).map(x => x.__maerke || 'NY') } }"""


def _saet(page, spec: str):
    page.evaluate(f"() => {{ const b = window.__bloeg; window.__saet({spec}); }}")
    page.wait_for_timeout(300)


def test_maalbar_rulleflade(page):
    # begge flader ligger i ÉT besvarelsessegment (data-gruppe), ikke to
    assert page.evaluate("document.querySelectorAll('[data-segment=besvarelse]').length") == 1
    s = page.evaluate(STATUS_JS)
    assert s["scrollHoejde"] > s["klient"] + 300, s
    assert s["asider"] == ["M0", "M1"], s


def test_produktionens_scrollforankring_er_slaaet_fra_for_fladerne(page):
    # `.transcript * { overflow-anchor: none }` (transcript-ydelse.css). Uden den nulstiller Chromium
    # scrollTop til 0 ved omordning (målt i harness uden `.transcript`: 120 -> 0; med overflow-anchor:none: 120 -> 120).
    assert page.evaluate("getComputedStyle(document.querySelector('section.native-rich')).overflowAnchor") == "none"


def test_opdatering_bevarer_fokus_og_rulleposition(page):
    page.focus(SLIDER("P"))
    page.evaluate("() => { document.getElementById('rulle').scrollTop = 260 }")
    foer = page.evaluate(STATUS_JS)
    assert foer["aktiv"] and "Skyder P" in foer["aktiv"], foer
    assert foer["scrollTop"] > 200, foer
    for rev in (1, 2, 3):
        _saet(page, f"[b('P', {rev}), b('Q', 0)]")
    efter = page.evaluate(STATUS_JS)
    assert efter["aktiv"] == foer["aktiv"], (foer, efter)
    assert efter["scrollTop"] == foer["scrollTop"], (foer, efter)
    assert efter["asider"] == ["M0", "M1"] and efter["skydere"] == foer["skydere"], efter
    assert "rev 3" in page.inner_text("#rulle")
    assert not page.errors


def test_omordning_bevarer_noder_rulleposition_og_fokus_paa_ikke_flyttet_flade(page):
    # [P,Q] -> [Q,P]: React flytter P's DOM; Q står stille. Fokus på Q's skyder må overleve.
    page.focus(SLIDER("Q"))
    page.evaluate("() => { document.getElementById('rulle').scrollTop = 120 }")
    foer = page.evaluate(STATUS_JS)
    assert "Skyder Q" in (foer["aktiv"] or ""), foer
    _saet(page, "[b('Q', 0), b('P', 0)]")
    efter = page.evaluate(STATUS_JS)
    assert sorted(efter["asider"]) == ["M0", "M1"], efter  # ingen ny node (ingen remount)
    assert efter["asider"] == ["M1", "M0"], efter  # rækkefølgen er faktisk vendt
    assert sorted(efter["skydere"]) == sorted(foer["skydere"]), efter
    assert efter["aktiv"] == foer["aktiv"], (foer, efter)
    assert not page.errors


def test_omordning_bevarer_noder_og_fokus_ogsaa_naar_fokus_paa_flyttet_flade(page):
    # Fokus på P (den node React flytter). Måler ÆRLIGT hvad Chromium gør; noder/scroll skal holde.
    page.focus(SLIDER("P"))
    page.evaluate("() => { document.getElementById('rulle').scrollTop = 120 }")
    foer = page.evaluate(STATUS_JS)
    _saet(page, "[b('Q', 0), b('P', 0)]")
    efter = page.evaluate(STATUS_JS)
    print("FOKUS-PAA-FLYTTET:", foer["aktiv"], "->", efter["aktiv"])
    assert efter["asider"] == ["M1", "M0"], efter
    assert efter["aktiv"] == foer["aktiv"], f"fokus tabt ved DOM-flytning: {foer['aktiv']} -> {efter['aktiv']}"


def _omordn_ved_rulleposition(page, top: int):
    page.evaluate(f"() => {{ document.getElementById('rulle').scrollTop = {top} }}")
    foer = page.evaluate(STATUS_JS)
    _saet(page, "[b('Q', 0), b('P', 0)]")
    return foer, page.evaluate(STATUS_JS)


def test_omordning_bevarer_lille_rulleposition(page):
    foer, efter = _omordn_ved_rulleposition(page, 30)
    assert efter["scrollTop"] == foer["scrollTop"] == 30, (foer, efter)


def test_omordning_bevarer_stor_rulleposition(page):
    foer, efter = _omordn_ved_rulleposition(page, 200)
    assert efter["scrollTop"] == foer["scrollTop"] == 200, (foer, efter)
