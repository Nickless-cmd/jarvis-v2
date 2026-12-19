"""Præsentationsgrænsen, bevist — ikke beskrevet.

Skive 0/1 af Creative Presentation Runtime (3/12-2026). To ting måles her:

1. CSP'en slipper intet netværk ud: `http:`, `https:`, `//…`, `*`, `'self'`
   og `<script src>` er ikke tilladt af nogen direktiv, og model-indhold står
   altid EFTER CSP-meta'en. (En browser-kørsel er ikke del af denne test; den
   bevisfører at politikken ER den vi mener, og at den står først.)
2. Guarden lader ikke et modelskrevet dokument udgive sig for at være pakket.
   Før rettelsen slap `<!doctype html><html>…` forbi pakningen UDEN CSP.

Plus tilstedeværelse (ikke blot «ikke fraværende») i det sæt modellen får.
"""

from __future__ import annotations

import json
import re

import pytest

from core.services.jarvis_ui_guard import _DEGRADERET, normalisér
from core.services.widget_dokument import CSP, pak

_TILLADT_KILDER = {"'none'", "data:", "'unsafe-inline'"}
_NETVAERK = ("http:", "https:", "//", "*", "'self'", "ws:", "wss:", "blob:", "unsafe-eval")


def _direktiver() -> dict[str, list[str]]:
    ud: dict[str, list[str]] = {}
    for del_ in CSP.split(";"):
        dele = del_.split()
        if dele:
            ud[dele[0]] = dele[1:]
    return ud


def test_csp_har_kun_none_data_og_inline_som_kilder():
    d = _direktiver()
    assert d["default-src"] == ["'none'"]
    for navn, kilder in d.items():
        assert set(kilder) <= _TILLADT_KILDER, f"{navn} tillader {kilder}"


@pytest.mark.parametrize("kilde", _NETVAERK)
def test_ingen_netvaerkskilde_staar_i_csp(kilde):
    for navn, kilder in _direktiver().items():
        assert kilde not in kilder, f"{navn} tillader {kilde}"
    assert kilde not in CSP.replace("'none'", "")


def test_netvaerksdirektiver_er_ikke_aabnet_og_falder_paa_default_none():
    d = _direktiver()
    for navn in ("connect-src", "frame-src", "object-src", "child-src", "worker-src"):
        assert navn not in d, f"{navn} er sat eksplicit — det ville overstyre default-src"


@pytest.mark.parametrize(
    "fragment",
    [
        '<script src="https://evil.example/x.js"></script>',
        '<script src="http://evil.example/x.js"></script>',
        '<script src="//evil.example/x.js"></script>',
        '<img src="//evil.example/p.png">',
        '<video src="https://evil.example/v.mp4"></video>',
        '<iframe src="https://evil.example/"></iframe>',
    ],
)
def test_modelindhold_staar_efter_csp_og_aldrig_foer(fragment):
    dok = pak(fragment, luft=False)
    csp_pos = dok.index("Content-Security-Policy")
    assert dok.count("Content-Security-Policy") == 1
    assert dok.index(fragment) > csp_pos
    # Ingen ekstern <script src> i serverens eget hoved — kun modellens fragment
    hoved = dok[: dok.index(fragment)]
    assert not re.search(r"<script[^>]+src=", hoved, re.I)


def _blok(html: str) -> str:
    return "```jarvis-ui\n" + json.dumps({"type": "html", "title": "t", "html": html}) + "\n```"


def _html_ud(tekst: str) -> str:
    return json.loads(tekst.split("\n", 1)[1].rsplit("\n```", 1)[0])["html"]


@pytest.mark.parametrize(
    "doc",
    [
        '<!doctype html><html><body><script src="https://evil.example/x.js"></script></body></html>',
        "<html><body>ingen csp</body></html>",
        # Falsk CSP-meta bagest efter et eget hoved er stadig ikke vores pakning
        '<!doctype html><html><head><meta http-equiv="Content-Security-Policy" '
        'content="default-src *"></head></html>',
    ],
)
def test_fremmed_dokument_erklaeres_doedt_og_slipper_ikke_igennem_uden_csp(doc):
    ud = normalisér(_blok(doc))
    assert ud == _DEGRADERET
    assert "evil.example" not in ud


def test_html_i_chat_afvises_selv_om_fragment_kan_pakkes():
    fragment = '<p id="x">hej</p>'
    assert CSP in pak(fragment, luft=False)
    en = normalisér(_blok(fragment))
    assert en == _DEGRADERET and fragment not in en
    to = normalisér(en)
    assert to == en  # kan køre to gange uden at ødelægge fladen


def test_video_data_uri_pakkes_men_afvises_i_chat():
    frag = '<video controls src="data:video/mp4;base64,AAAA"></video>'
    ud = pak(frag, luft=False)
    assert frag in ud and "media-src data:" in ud
    assert normalisér(_blok(ud)) == _DEGRADERET


# ── Tilstedeværelse i det sæt modellen faktisk får ───────────────────────────

_PRAESENTATION = {
    "vaelg_flade", "vis_widget", "vis_graf", "render_mermaid",
    "pollinations_image", "pollinations_video", "pollinations_video_edit",
    "hf_text_to_video", "slides_create",
}


@pytest.mark.parametrize("scope", ["chat", "code"])
def test_praesentationsvaerktoejer_er_til_stede_for_owner(scope):
    from core.tools.simple_tools import TOOL_DEFINITIONS
    from core.tools.tool_scoping import allowed_tool_names

    alle = [t["function"]["name"] for t in TOOL_DEFINITIONS]
    assert _PRAESENTATION <= set(alle), "et værktøj findes ikke i kilden"
    givet = allowed_tool_names(role="owner", scope=scope, all_names=alle)
    mangler = _PRAESENTATION - givet
    assert not mangler, f"{scope}: ikke nåelige for modellen: {sorted(mangler)}"


# ── vaelg_flade fejler lukket for html når guarden ikke kan kaldes ───────────

def test_html_flade_fejler_lukket_naar_guarden_kaster(monkeypatch):
    import core.services.jarvis_ui_guard as g
    from core.tools.surface_tools import _byg_flade_blok

    def _kast(_t, **_kwargs):
        raise RuntimeError("guard nede")

    monkeypatch.setattr(g, "_normalisér_indre", _kast)
    blok, fejl = _byg_flade_blok("html", {"html": "<p>x</p>"})
    assert blok is None and fejl

    # Uvaliderede dataflader må heller ikke frigives ved guardfejl.
    blok2, fejl2 = _byg_flade_blok("chart", {"title": "t", "points": [1, 2]})
    assert blok2 is None and fejl2
