"""`mermaid_render` — server-side mermaid → SVG.

Målt 7/10-2026: mermaid kan IKKE rende i ren node. Den kræver `document`,
`CSSStyleSheet` og en layout-motor til `getBBox()`. jsdom har ingen layout, så
hver shim avler den næste fejl (seks forsøg, sidste viewBox 26 px i stedet for
115). Playwrights chromium-binær rendrede korrekt i første forsøg — derfor er
vejen en browser, og disse tests holder den der.

Testene dækker de led der kan knække tavst: at binærerne findes, at
tilgængeligheds-tjekket siger sandt når de gør, og at en tom eller for stor
kilde afvises med en læsbar fejl i stedet for at kaste ukendt.
"""
from __future__ import annotations

import pytest

from core.services import mermaid_render as mr
from core.services.mermaid_render import (
    MAX_KILDE_BYTES,
    MermaidFejl,
    find_chrome,
    find_mermaid,
    render,
    tilgaengelig,
)

#: Rendering kraever Playwrights chromium. Den ligger i
#: `~/.cache/ms-playwright/chromium-1208` paa CT105 og typisk INGEN andre
#: steder — heller ikke paa udviklermaskinen.
#:
#: Foer 7/10-2026 fejlede de tests bare dér. Otte roede i hver koersel betyder
#: at suiten ikke kan bruges som vagt paa den maskine man udvikler paa, og det
#: er ikke en teoretisk pris: samme dag laa 16 AEGTE fejl usete blandt dem.
#:
#: Et skip er ikke det samme som at opgive kravet. Kravet om at binaeren ER
#: installeret hoerer til den vaert der serverer mermaid, og det hoerer i et
#: deploy-tjek — ikke i en unittest der koerer alle mulige steder. Her maales i
#: stedet det der KAN maales overalt: at `tilgaengelig()` fortaeller sandheden.
KRAEVER_CHROMIUM = pytest.mark.skipif(
    not tilgaengelig()[0],
    reason="Playwrights chromium findes ikke paa denne vaert "
           "(se CHROME_STIER) — rendering kan ikke proeves her",
)


def test_tilgaengelig_fortaeller_sandheden_om_binaeren():
    """Vaert-uafhaengig: begge udfald paastaas, saa opdagelsen selv er vogtet.

    Den gamle udgave var `assert find_chrome() is not None` — altsaa et
    DEPLOY-tjek forklaedt som en unittest. Den sagde intet om hvorvidt koden
    virker; kun om maskinen var den rigtige. Her maales i stedet at
    `tilgaengelig()` ikke kan lyve nogen af vejene.
    """
    sti = find_chrome()
    klar, grund = tilgaengelig()
    if sti is None:
        assert klar is False
        assert "chromium" in grund.lower(), grund
    else:
        assert sti.is_file()
        # mermaid.js kan stadig mangle — saa skal grunden sige DET, ikke
        # chromium.
        if find_mermaid() is None:
            assert klar is False and "mermaid" in grund.lower(), grund
        elif klar:
            assert grund == "klar"
        else:
            # Fil-eksistens er ikke readiness: sandbox/cgroup kan mangle.
            assert "sandbox" in grund.lower() or "cgroup" in grund.lower(), grund


def test_mermaid_js_findes():
    """Mermaid genbruges fra desk's node_modules — ikke en kopi til serveren."""
    sti = find_mermaid()
    assert sti is not None, "mermaid.js ikke fundet (se MERMAID_STIER)"
    assert sti.is_file()


@KRAEVER_CHROMIUM
def test_tilgaengelig_siger_klar_naar_binaererne_er_der():
    klar, grund = tilgaengelig()
    assert klar is True, f"rendereren er ikke klar: {grund}"


def test_tom_kilde_afvises():
    with pytest.raises(MermaidFejl, match="tom"):
        render("   ")


def test_for_stor_kilde_afvises():
    """Et diagram er en visning, ikke en applikation — samme ånd som widgeten."""
    with pytest.raises(MermaidFejl, match="bytes"):
        render("x" * (MAX_KILDE_BYTES + 1))


@KRAEVER_CHROMIUM
def test_gyldig_kilde_giver_svg():
    """Den ægte ende-til-ende-test: mermaid-syntaks ind, SVG ud."""
    svg = render("flowchart LR\n  A[En] --> B[To]")
    assert "<svg" in svg
    assert "viewBox" in svg


@KRAEVER_CHROMIUM
def test_ugyldig_kilde_giver_laesbar_fejl():
    """Dårlig syntaks skal give en MermaidFejl med en brugbar besked.

    KRAEVER chromium, selvom den «bestod» uden: `render` rejser samme
    `MermaidFejl` naar binaeren mangler, saa testen fangede sin egen
    forudsaetning i stedet for daarlig syntaks. En test der bestaar af den
    forkerte grund er vaerre end en der fejler.
    """
    with pytest.raises(MermaidFejl):
        render("flowchart TD\n  A[Start --> B")


# ── Gantt-kolonner (companion-paritet 27/12-2026) ─────────────────────
# Samme eksempler som desk-testen for rensGanttKolonner: reglen findes to
# steder (desk rendrer klient-side, mobilen server-side), så eksemplerne
# skal være de samme, ellers driver de to regler fra hinanden tavst.

from core.services.mermaid_render import rens_gantt_kolonner


def test_gantt_titel_med_kolon_renses():
    kilde = "gantt\n  title Plan: Q1\n  Opgave :a1, 2026-01-01, 3d"
    assert "title Plan： Q1" in rens_gantt_kolonner(kilde)


def test_gantt_sektion_og_opgavenavn_med_kolon_renses_metadata_staar():
    kilde = (
        "gantt\n  section Fase: 1\n"
        "  Review: kode :a1, 2026-01-01, 3d\n"
        "  Anden :after a1, 2d"
    )
    renset = rens_gantt_kolonner(kilde)
    assert "section Fase： 1" in renset
    assert "Review： kode :a1, 2026-01-01, 3d" in renset
    assert "Anden :after a1, 2d" in renset


def test_gantt_uden_tekstkolonner_er_uroert():
    kilde = "gantt\n  dateFormat YYYY-MM-DD\n  Opgave :done, a1, 2026-01-01, 3d"
    assert rens_gantt_kolonner(kilde) == kilde


def test_gantt_klokkeslaet_er_uroert():
    """Gyldig HH:mm-gantt må ikke ødelægges af rensningen.

    Den gamle regel tog den SIDSTE kolon som metadata-kolon; i
    ``QA :t2, 10:00, 11:15`` er det klokkeslætets kolon, metadataen
    efter den (``15``) lignede ikke metadata, og ALLE kolonner blev
    fuldbredde — også metadata-kolonnet selv.
    """
    kilde = (
        "gantt\n  dateFormat HH:mm\n  axisFormat %H:%M\n"
        "  Dev :t1, 09:00, 10:00\n"
        "  QA :t2, 10:00, 11:15\n"
        "  Efter :after t2, 1h"
    )
    assert rens_gantt_kolonner(kilde) == kilde


def test_gantt_klokkeslaet_med_tekstkolon_i_navnet():
    """Tekst-kolon renses, men klokkeslæt og metadata står urørt."""
    kilde = "gantt\n  dateFormat HH:mm\n  QA: tjek :t2, 10:00, 11:15"
    assert rens_gantt_kolonner(kilde) == (
        "gantt\n  dateFormat HH:mm\n  QA： tjek :t2, 10:00, 11:15"
    )
    # Klokkeslæt i selve navnet: dets kolon er tekst og renses, mens
    # metadataens klokkeslæt står.
    kilde2 = "gantt\n  Moede 10:00 :t2, 11:00, 12:00"
    assert rens_gantt_kolonner(kilde2) == "gantt\n  Moede 10：00 :t2, 11:00, 12:00"


def test_gantt_dato_med_klokkeslaet_og_status_er_uroert():
    kilde = (
        "gantt\n  dateFormat YYYY-MM-DD HH:mm\n"
        "  QA :crit, t2, 2026-01-01 10:00, 2026-01-01 11:15\n"
        "  Uden id :10:00, 11:15"
    )
    assert rens_gantt_kolonner(kilde) == kilde


def test_ikke_gantt_er_uroert():
    kilde = "flowchart TD\n  A[Plan: Q1] --> B[Tid: nu]"
    assert rens_gantt_kolonner(kilde) == kilde
    sekvens = "sequenceDiagram\n  A->>B: Hej: der"
    assert rens_gantt_kolonner(sekvens) == sekvens


# ── P1-grænse (27/12-2026) ───────────────────────────────────────────
import html as _html
import json as _json
import struct as _struct
import threading as _threading
import time as _time
import zlib as _zlib

from core.services import mermaid_render as _mr


def test_s01_s02_scriptgraense_forbliver_data():
    for kilde in (
        'flowchart TD\n A["</script><p>markoer</p>"]',
        'flowchart TD\n A["</ScRiPt ><!-- <script>"]',
    ):
        side = _mr._side(kilde)
        assert "</script><p>" not in side
        assert "<p>markoer</p>" not in side
        assert side.count("<script") == 2 and side.count("</script>") == 2


def test_s03_unicode_round_trip_i_scriptdata():
    kilde = 'flowchart TD\n A["Æble & < > \\"citat\\" / \u2028\u2029"]'
    encoded = _mr._json_for_html_script(kilde)
    assert _json.loads(encoded) == kilde
    assert "<" not in encoded and ">" not in encoded and "&" not in encoded


def test_s04_titel_afkodes_praecis_en_gang():
    svg = '<svg viewBox="0 0 10 10"><text>&lt;rect /&gt; &amp; &quot;x&quot;</text></svg>'
    dom = "<title>" + _html.escape(_json.dumps({"ok": True, "svg": svg})) + "</title>"
    assert _mr._parse_result_dom(dom.encode()) == svg


def test_s05_direktiv_og_frontmatter_afvises():
    for kilde in (
        "%%{init: {'securityLevel':'loose'}}%%\nflowchart TD\n A-->B",
        "---\nconfig:\n  securityLevel: loose\n---\nflowchart TD\n A-->B",
    ):
        with pytest.raises(_mr.MermaidUgyldig):
            _mr.valider_kilde(kilde)


def test_s06_resultatskema_er_strengt():
    bad = [
        '{"ok":true,"ok":true,"svg":"<svg viewBox=\\"0 0 1 1\\"/>"}',
        '{"ok":"true","svg":"<svg viewBox=\\"0 0 1 1\\"/>"}',
        '{"ok":true,"svg":42}',
        '{"ok":false,"fejl":42}',
        '[]',
    ]
    for payload in bad:
        dom = "<title>" + _html.escape(payload) + "</title>"
        with pytest.raises(_mr.MermaidUgyldig):
            _mr._parse_result_dom(dom.encode())


def test_s07_svg_aktivt_markup_afvises_foreignobject_bevares():
    ok = (
        '<svg viewBox="0 0 200 60"><foreignObject width="180" height="40">'
        '<div xmlns="http://www.w3.org/1999/xhtml">TEKST Æ</div>'
        "</foreignObject></svg>"
    )
    assert _mr.valider_svg(ok) == ok
    for svg in (
        '<svg viewBox="0 0 1 1"><script>x</script></svg>',
        '<svg viewBox="0 0 1 1"><rect onclick="x()"/></svg>',
        '<svg viewBox="0 0 1 1"><a href="https://example.invalid"><text>x</text></a></svg>',
        '<svg viewBox="0 0 1 1"><foreignObject><iframe src="x"/></foreignObject></svg>',
    ):
        with pytest.raises(_mr.MermaidUgyldig):
            _mr.valider_svg(svg)


def test_r02_r03_raa_og_normaliserede_bytes_foer_browser():
    with pytest.raises(_mr.MermaidUgyldig):
        _mr.valider_kilde("æ" * 10_001)  # 20.002 UTF-8 bytes
    # Gantt-normalisering udvider ':' (1 byte) til fuldbredde (3 bytes).
    kilde = "gantt\n" + "\n".join("title " + ":" * 100 for _ in range(90))
    assert len(kilde.encode()) < _mr.MAX_KILDE_BYTES
    with pytest.raises(_mr.MermaidUgyldig):
        _mr.valider_kilde(kilde)


def _test_png(width=2, height=2):
    def chunk(kind, payload):
        return (_struct.pack(">I", len(payload)) + kind + payload
                + _struct.pack(">I", _zlib.crc32(kind + payload) & 0xFFFFFFFF))
    ihdr = _struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00"
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


def test_r07_png_valideres_strengt():
    assert _mr.valider_png(_test_png())[1:] == (2, 2)
    for png in (b"not png", _test_png(0, 2), _test_png(1401, 2),
                _test_png()[:-1], _test_png() + b"trailing"):
        with pytest.raises(_mr.MermaidUgyldig):
            _mr.valider_png(png)


def test_f2_browser_argv_har_no_sandbox_kun_inde_i_bwrap(tmp_path, monkeypatch):
    chrome = tmp_path / "chrome"
    mermaid = tmp_path / "mermaid.min.js"
    chrome.write_text("x")
    mermaid.write_text("x")
    argv = _mr._browser_argv(
        chrome=chrome, mermaid=mermaid, job_dir=tmp_path,
        unit="jarvis-mermaid-test.scope",
        deadline=_time.monotonic() + 20,
        stage_args=["--dump-dom", "file:///job/diagram.html"],
    )
    joined = "\0".join(argv)
    # --no-sandbox er kun acceptabelt inde i bwrap: nested userns er blokeret
    # (uid_map: Operation not permitted, målt 28/12-2026), så Chromiums egen
    # sandkasse kan ikke etableres der — bwrap er sandkassen.
    assert "--no-sandbox" in argv
    assert "--unshare-all" in argv and "--clearenv" in argv
    assert argv.index("--no-sandbox") > argv.index("--unshare-all")
    assert "TasksMax=128" in joined and "MemoryMax=768M" in joined
    assert "CPUQuota=200%" in joined and "MemorySwapMax=0" in joined
    assert "/opt/mermaid/chromium" in argv
    assert "/opt/mermaid/mermaid.min.js" in argv
    assert "--user-data-dir=/tmp/profile" in argv


def test_f3_admission_er_global_og_pr_principal(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_MERMAID_LOCK_DIR", str(tmp_path / "locks"))
    first = _mr._acquire_permit("user:a")
    try:
        with pytest.raises(_mr.MermaidOptaget):
            _mr._acquire_permit("user:a")
        second = _mr._acquire_permit("user:b")
        try:
            with pytest.raises(_mr.MermaidOptaget):
                _mr._acquire_permit("user:c")
        finally:
            second.release()
    finally:
        first.release()


def _fake_stages(monkeypatch, *, delay=0.0, fail=False):
    calls = {"svg": 0, "png": 0}
    lock = _threading.Lock()

    def fake_svg(normalized, *, deadline, cancel_event):
        with lock:
            calls["svg"] += 1
        if delay:
            _time.sleep(delay)
        if fail:
            raise _mr.MermaidUgyldig("mermaid afviste diagrammet")
        return '<svg viewBox="0 0 10 10"></svg>'

    def fake_png(svg, *, bredde, maks_hoejde, deadline, cancel_event):
        with lock:
            calls["png"] += 1
        return _test_png(), 2, 2

    monkeypatch.setattr(_mr, "_render_svg_locked", fake_svg)
    monkeypatch.setattr(_mr, "_rasterise_locked", fake_png)
    return calls


def test_c03_c04_singleflight_deler_succes_og_fejl(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_MERMAID_LOCK_DIR", str(tmp_path / "locks"))
    _mr._clear_cache_for_tests()
    calls = _fake_stages(monkeypatch, delay=0.05)
    results, errors = [], []

    def call():
        try:
            results.append(_mr.render_png(
                "flowchart TD\n A-->B", principal="user:a", caller="api"))
        except BaseException as exc:
            errors.append(exc)

    threads = [_threading.Thread(target=call) for _ in range(6)]
    for t in threads: t.start()
    for t in threads: t.join(5)
    assert errors == [] and len(results) == 6 and calls["svg"] == 1

    _mr._clear_cache_for_tests()
    calls = _fake_stages(monkeypatch, delay=0.05, fail=True)
    results, errors = [], []
    threads = [_threading.Thread(target=call) for _ in range(6)]
    for t in threads: t.start()
    for t in threads: t.join(5)
    assert results == [] and len(errors) == 6 and calls["svg"] == 1


def test_c07_cache_er_principal_scopet_og_bundet(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_MERMAID_LOCK_DIR", str(tmp_path / "locks"))
    _mr._clear_cache_for_tests()
    calls = _fake_stages(monkeypatch)
    _mr.render_png("flowchart TD\n A-->B", principal="user:a", caller="api")
    _mr.render_png("flowchart TD\n A-->B", principal="user:a", caller="api")
    _mr.render_png("flowchart TD\n A-->B", principal="user:b", caller="api")
    assert calls["svg"] == 2
    assert _mr._cache_bytes <= _mr.CACHE_MAX_BYTES
    assert len(_mr._cache) <= _mr.CACHE_MAX_ENTRIES


def test_r05_output_caps_under_produktion(tmp_path):
    import sys as _sys
    with pytest.raises(_mr.MermaidUgyldig):
        _mr._run_bounded(
            [_sys.executable, "-c", "print('x' * 100000)"],
            unit="jarvis-mermaid-test.scope",
            deadline=_time.monotonic() + 5,
            cancel_event=None, job_dir=tmp_path, stdout_cap=1024,
        )


def test_t01_t02_timeout_og_cancel_reaper_barn(tmp_path):
    import sys as _sys
    with pytest.raises(_mr.MermaidTimeout):
        _mr._run_bounded(
            [_sys.executable, "-c", "import time; time.sleep(5)"],
            unit="jarvis-mermaid-test.scope",
            deadline=_time.monotonic() + 0.1,
            cancel_event=None, job_dir=tmp_path,
        )
    cancel = _threading.Event()
    cancel.set()
    with pytest.raises(_mr.MermaidAnnulleret):
        _mr._run_bounded(
            [_sys.executable, "-c", "import time; time.sleep(5)"],
            unit="jarvis-mermaid-test.scope",
            deadline=_time.monotonic() + 5,
            cancel_event=cancel, job_dir=tmp_path,
        )


def test_c07_cache_byte_og_entry_caps(monkeypatch):
    _mr._clear_cache_for_tests()
    monkeypatch.setattr(_mr, "CACHE_MAX_BYTES", 300)
    monkeypatch.setattr(_mr, "CACHE_MAX_ENTRIES", 2)
    for i in range(5):
        _mr._cache_put(f"k{i}", _mr._CacheEntry(
            expires=_time.monotonic() + 60, size=200,
            result=(b"x" * 200, 1, 1)))
    assert len(_mr._cache) <= 2
    assert _mr._cache_bytes <= 300


def test_m07_events_er_metadata_only(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_MERMAID_LOCK_DIR", str(tmp_path / "locks"))
    _mr._clear_cache_for_tests()
    _fake_stages(monkeypatch)
    events = []
    monkeypatch.setattr(_mr, "_emit", lambda kind, payload: events.append((kind, payload)))
    kilde = "flowchart TD\n A[HemmeligLabel]-->B"
    _mr.render_png(kilde, principal="user:hemmelig", caller="api")
    text = repr(events)
    assert "HemmeligLabel" not in text
    assert "user:hemmelig" not in text
    assert [k for k, _ in events] == [
        "mermaid.requested", "mermaid.admitted",
        "mermaid.succeeded", "mermaid.cleaned",
    ]


def test_watch_cancel_afsluttes_ved_succes_og_to_ventende(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_MERMAID_LOCK_DIR", str(tmp_path / "locks"))
    _mr._clear_cache_for_tests()
    _fake_stages(monkeypatch, delay=0.2)
    foer = {t.name for t in _threading.enumerate()}
    resultater, fejl = [], []

    def kald():
        try:
            resultater.append(_mr.render_png(
                "flowchart TD\n A-->B", principal="user:a", caller="api",
                cancel_event=_threading.Event()))
        except BaseException as exc:
            fejl.append(exc)

    traade = [_threading.Thread(target=kald) for _ in range(2)]
    for t in traade:
        t.start()
    for t in traade:
        t.join(timeout=10)
    assert fejl == [] and len(resultater) == 2
    # Ingen watcher må hænge efter succes uden cancel.
    deadline = _time.monotonic() + 2
    while _time.monotonic() < deadline:
        if not [t for t in _threading.enumerate()
                if t.name == "mermaid-cancel-watch" and t.is_alive()]:
            break
        _time.sleep(0.02)
    assert not [t for t in _threading.enumerate()
                if t.name == "mermaid-cancel-watch" and t.is_alive()]


def test_readiness_kraever_faktisk_renderproeve(monkeypatch):
    """Falsk grøn 28/12: bwrap+true bestod, Chromium døde (exit 134).

    Readiness må kun sige klar når begge stadier faktisk rendrer.
    """
    from core.services import mermaid_render as mr

    monkeypatch.setattr(mr, "_probe_cache", None)
    monkeypatch.setattr(mr, "find_chrome", lambda: mr.Path("/x/chrome"))
    monkeypatch.setattr(mr, "find_mermaid", lambda: mr.Path("/x/mermaid.js"))
    monkeypatch.setattr(mr, "_asset_hash", lambda p: "0" * 64)

    def boom(*a, **k):
        raise mr.MermaidUtilgaengelig("No usable sandbox")
    monkeypatch.setattr(mr, "_render_svg_locked", boom)
    assert mr.readiness()["ready"] is False

    monkeypatch.setattr(mr, "_probe_cache", None)
    seen = {}
    def fake_svg(kilde, *, deadline, cancel_event, _skip_probe=False):
        seen["svg_skip"] = _skip_probe
        return "<svg viewBox='0 0 10 10'></svg>"
    def fake_png(svg, *, bredde, maks_hoejde, deadline, cancel_event,
                 _skip_probe=False):
        seen["png_skip"] = _skip_probe
        return b"\x89PNG", 10, 10
    monkeypatch.setattr(mr, "_render_svg_locked", fake_svg)
    monkeypatch.setattr(mr, "_rasterise_locked", fake_png)
    assert mr.readiness()["ready"] is True
    assert seen == {"svg_skip": True, "png_skip": True}


def test_readiness_negativ_trin2_efter_gyldig_svg(monkeypatch):
    """Gyldig SVG er ikke nok: fejler rasteriseringen, er readiness False.

    GPT-fund 28/12: den positive prøve og trin-1-fejlen var dækket, men
    ikke gyldig SVG efterfulgt af fejl i ``_rasterise_locked``.
    """
    from core.services import mermaid_render as mr

    monkeypatch.setattr(mr, "_probe_cache", None)
    monkeypatch.setattr(mr, "find_chrome", lambda: mr.Path("/x/chrome"))
    monkeypatch.setattr(mr, "find_mermaid", lambda: mr.Path("/x/mermaid.js"))
    monkeypatch.setattr(mr, "_asset_hash", lambda p: "0" * 64)

    gyldig_svg = "<svg viewBox='0 0 10 10'></svg>"
    seen = {}

    def fake_svg(kilde, *, deadline, cancel_event, _skip_probe=False):
        seen["svg_skip"] = _skip_probe
        return gyldig_svg

    def boom_png(svg, *, bredde, maks_hoejde, deadline, cancel_event,
                 _skip_probe=False):
        seen["png_svg"] = svg
        seen["png_skip"] = _skip_probe
        raise mr.MermaidUtilgaengelig("rasterisering fejlede")

    monkeypatch.setattr(mr, "_render_svg_locked", fake_svg)
    monkeypatch.setattr(mr, "_rasterise_locked", boom_png)

    data = mr.readiness()
    assert data["ready"] is False
    assert data["sandbox"] is False
    # Trin 2 fik præcis den gyldige SVG fra trin 1, begge som probe.
    assert seen == {"svg_skip": True, "png_svg": gyldig_svg,
                    "png_skip": True}


def test_headless_shell_forst_og_nofile_loft():
    """Fuld Chrome 145 hænger i dump-dom/screenshot (målt Nexus 28/12);
    headless shell med korrekt Playwright-sti skal vælges først, og
    nofile-loftet må ikke dræbe zygoten (128 gav Too many open files)."""
    assert "chrome-headless-shell" in str(mr.CHROME_STIER[0])
    assert mr.WORKER_OPEN_FILES >= 512
