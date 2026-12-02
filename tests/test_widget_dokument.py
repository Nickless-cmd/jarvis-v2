"""Sikkerhedsgraensen om en widget — pinnet, fordi den er en GRAENSE.

Det er den foerste gang model-skrevet markup renderes i en af Bjoerns
klienter. Husets hidtidige regel var et klart nej (`MermaidBlock`:
«bibliotekets tilsigtede API, ikke model-HTML»), saa de egenskaber der
erstatter reglen skal kunne fejle en test hvis nogen svaekker dem.

To lag, uafhaengige: CSP'en her, og sandkassen i klienten. Testene her daekker
laget paa serveren — det der deles af begge klienter og derfor ikke kan drive.
"""

from __future__ import annotations

import pytest

from core.services.widget_dokument import (
    CSP,
    MAX_HTML_BYTES,
    WidgetFejl,
    pak,
)


def test_dokumentet_naegter_ALT_netvaerk():
    """`default-src 'none'` er hele grunden til at vi tør rendere model-HTML:
    selv en perfekt sandkasse-omgaaelse kan ikke sende noget ud."""
    d = pak("<p>hej</p>")
    assert "default-src 'none'" in d
    assert "Content-Security-Policy" in d
    # Ingen af disse maa nogensinde aabne en vej ud.
    for forbudt in ("connect-src", "frame-src", "*", "https:", "http:"):
        assert forbudt not in CSP, f"{forbudt!r} i CSP'en aabner netvaerk"


def test_kun_data_til_billeder_og_fonte():
    """En widget skal baere sit eget indhold, ikke hente det."""
    assert "img-src data:" in CSP and "font-src data:" in CSP


def test_formularer_og_base_er_lukket():
    """`form-action 'none'` lukker den aeldste exfiltrations-vej af alle, og
    `base-uri 'none'` hindrer at en injiceret <base> flytter relative stier."""
    assert "form-action 'none'" in CSP and "base-uri 'none'" in CSP


def test_et_HELT_dokument_afvises():
    """Et dokument med sin egen <head> ville baere sin EGEN (manglende) CSP.
    Vi pakker fragmenter, saa politikken altid er vores."""
    for raa in ("<!doctype html><html><body>x</body></html>",
                "<html><head></head><body>x</body></html>",
                "  <!DOCTYPE HTML>\n<p>x</p>"):
        with pytest.raises(WidgetFejl, match="FRAGMENT"):
            pak(raa)


def test_tom_html_afvises():
    for raa in ("", "   ", "\n\t "):
        with pytest.raises(WidgetFejl, match="tom"):
            pak(raa)


def test_stoerrelses_loftet_haandhaeves():
    assert pak("x" * (MAX_HTML_BYTES - 100))        # lige under skal virke
    with pytest.raises(WidgetFejl, match="hoejst"):
        pak("x" * (MAX_HTML_BYTES + 1))


def test_loftet_maales_i_BYTES_ikke_tegn():
    """Et dansk tegn er to bytes i UTF-8. Maaltes loftet i tegn, kunne en
    widget paa 256k tegn blive en fil paa 512 KB."""
    næsten = "æ" * (MAX_HTML_BYTES // 2 + 10)      # over loftet i bytes
    assert len(næsten) < MAX_HTML_BYTES             # men under i TEGN
    with pytest.raises(WidgetFejl, match="hoejst"):
        pak(næsten)


def test_titlen_kan_ikke_bryde_ud_af_sit_element():
    """Titlen er model-skrevet. `<` og `>` fjernes, saa den ikke kan lukke
    <title> og aabne et <script> FOER CSP-metaen er naaet."""
    d = pak("<p>x</p>", titel="</title><script>alert(1)</script>")
    assert "<script>alert(1)</script>" not in d
    assert "<title>" in d and d.count("<title>") == 1


def test_titlen_falder_tilbage_naar_den_bliver_tom():
    d = pak("<p>x</p>", titel="<<>>")
    assert "<title>widget</title>" in d


def test_baggrunden_er_gennemsigtig_saa_den_foelger_klientens_tema():
    """En widget kan ikke kende hans lyse/moerke tema. Gennemsigtig baggrund +
    `color-scheme: light dark` lader klientens flade skinne igennem."""
    d = pak("<p>x</p>")
    assert "background:transparent" in d and "color-scheme: light dark" in d


def test_dokumentet_bruger_mobilens_bredde_og_tillader_knib_zoom():
    """Uden viewport-meta antager Android WebView en ca. 980 px desktopside.
    Hele widgetten bliver saa skaleret ned til telefonens bredde og er ulæselig.
    Zoom maa samtidig forblive bruger-styret i fuldskærmsvisningen.
    """
    d = pak("<button>tryk</button>")
    assert 'name="viewport"' in d
    assert "width=device-width" in d
    assert "initial-scale=1" in d
    assert "maximum-scale=5" in d
    assert "user-scalable=yes" in d


def test_dokumentet_KLIPPER_ikke_sit_eget_indhold():
    """Dokumentet maa ikke klippe — klienten saetter hoejden.

    Denne test hed tidligere `test_dokumentet_kan_ikke_scrolle_internt` og
    kraevede `overflow:hidden`, med den begrundelse at `scrollHeight` ellers
    «maaler kun det SYNLIGE». Den begrundelse var forkert: `scrollHeight`
    maaler ALTID hele indholdet — det er `clientHeight` der maaler det synlige.

    MEN: linjen var heller ikke fejlen. Det troede jeg et oejeblik, og det er
    vaerd at skrive ned saa naeste ikke gaar samme vej. Maalt i Chrome i en
    sandkasset iframe giver `overflow:hidden` og `overflow:visible` BEGGE
    724 px — `scrollHeight` kollapser ikke. Den aegte aarsag til at Bjoerns
    widget stod fast paa 160 px var TIMING: klientens script maalte synkront
    ved parse (0 px) i stedet for efter load (724 px), samme dokument.

    Testen staar derfor paa det der ER sandt: dokumentet skal vokse med sit
    indhold, og klienten saetter rammens hoejde. Den paastaar ikke at vaere
    rettelsen.
    """
    d = pak("<p>x</p>")
    assert "overflow:hidden" not in d, (
        "overflow:hidden klipper indholdet i en sandkasse — body.scrollHeight "
        "kollapser til 0 og rammen laaser paa sin start-hoe jde"
    )
    assert "overflow:visible" in d, "dokumentet skal vokse med sit indhold"


def test_links_kan_ikke_klikkes():
    """Navigation ud af en widget er ikke en funktion vi har designet. CSP'en
    ville alligevel blokere hentningen, men en doed klik er aerligere end en
    der fejler i tavshed."""
    assert "pointer-events:none" in pak("<a href='x'>y</a>")


def test_fragmentet_staar_uaendret_i_dokumentet():
    """Vi sanitiserer IKKE — sandkassen er graensen. Testen findes for at
    nogen ikke senere tilfoejer en saniteringsliste og tror den er vaernet."""
    frag = "<div class='k'><b>tal</b> &amp; tegn</div>"
    assert frag in pak(frag)


# ── sendPrompt-kanalen og dens MAERKNING ────────────────────────────────────
#
# Staaende regel (Bjoern 3/10-2026): «alt der ikk er mig der har skrevet fra
# composer skal mærkes som fra systemet». Begrundelsen var konkret — umaerket
# injiceret tekst startede runder i hans navn.
#
# Memoryen navngiver tre fejl i den note der udloeste reglen. Testene nedenfor
# daekker alle tre: maerket SKAL vaere der, det maa IKKE vaere i jeg-form, og
# det maa IKKE baere en invitation.


def test_maerket_siger_hvem_der_skrev():
    from core.services.widget_dokument import maerke
    assert maerke("Cache-tal") == "[fra widget «Cache-tal»]"
    assert maerke("") == "[fra widget]"
    assert maerke("   ") == "[fra widget]"


def test_maerket_er_IKKE_i_jeg_form_og_baerer_INGEN_invitation():
    """De to oevrige fejl fra `alt_ikke_fra_composeren_skal_maerkes`. En
    kilde-angivelse er ikke en stemme, og «sig til, saa…» laeses paa naeste
    runde som om nogen HAR sagt til."""
    from core.services.widget_dokument import maerke
    m = maerke("Tabel").lower()
    for jeg in ("jeg ", "mig", "min ", "mit "):
        assert jeg not in m, f"maerket taler i jeg-form: {jeg!r}"
    for invitation in ("sig til", "bare sig", "skal jeg", "vil du"):
        assert invitation not in m, f"maerket inviterer: {invitation!r}"


def test_maerket_bages_IND_i_dokumentet():
    """Formatet maa kun have ÉN kilde. Skrev desk og mobil hver sin, ville de
    drive fra hinanden — `tool_text_two_copies`."""
    d = pak("<p>x</p>", titel="Cache-tal")
    assert "[fra widget «Cache-tal»]" in d
    assert "jarvis-widget-prompt" in d


def test_kanalen_findes_og_er_den_ENESTE_vej_tilbage():
    d = pak("<p>x</p>")
    assert "sendPrompt" in d and "window.jarvis" in d
    # Frosset, saa widget-koden ikke kan bytte funktionen ud under sig selv.
    assert "Object.freeze" in d
    # Begge klienter: iframe-vejen og WebView-vejen.
    assert "parent.postMessage" in d and "ReactNativeWebView" in d


def test_kanalen_afviser_det_der_ikke_er_tekst():
    """Vagten staar i dokumentet, saa den gaelder BEGGE klienter ens — en
    validering kun i desk ville mangle paa telefonen."""
    d = pak("<p>x</p>")
    assert "typeof tekst !== 'string'" in d
    assert "if (!t) return false" in d


def test_titlen_kan_ikke_bryde_ud_af_SCRIPTET():
    """To lag: `<`/`>` fjernes af `maerke`, OG maerket bages ind som en
    JSON-streng hvor `</` escapes. Strippen goer escapen unaaelig i dag — den
    staar som dybde, saa en senere fjernelse af strippen ikke aabner noget."""
    d = pak("<p>x</p>", titel="a</script><script>alert(1)")
    blok = d[d.index("<script>"):d.index("</script>")]
    assert "</script" not in blok, "titlen kunne lukke script-elementet"
    # Og maerket i chatten baerer ikke HTML-skrald videre.
    from core.services.widget_dokument import maerke
    assert "<" not in maerke("a</script>") and ">" not in maerke("a</script>")


# --- luft-flaget (2/12-2026, Bjørn: «det er for stort og ender i en frame med scroll») ---

def test_pak_uden_luft_har_hverken_padding_eller_graa_farve():
    """`html`-fladen skal smelte ind i beskeden, ikke staa som en widget.

    Maalt i Chromium 2/12-2026: med luft meldte dokumentet 186 px hvor
    indholdet fyldte 162 — rammen blev praecis 24 px for hoej. Uden luft er
    maal og indhold samme tal.
    """
    from core.services.widget_dokument import pak

    doc = pak("<p>hej</p>", titel="F", luft=False)
    assert "padding:0" in doc
    assert "color:inherit" in doc
    assert "padding:12px" not in doc
    assert "color:#8a8a8a" not in doc


def test_pak_med_luft_er_uaendret_for_widgets():
    """Widget-vejen maa ikke aendre sig: den ER en selvstaendig flade."""
    from core.services.widget_dokument import pak

    doc = pak("<p>hej</p>", titel="W")
    assert "padding:12px" in doc
    assert "color:#8a8a8a" in doc


def test_begge_pakninger_baerer_csp_og_doctype():
    """Luften er det ENESTE der skiller dem — sikkerheden er identisk."""
    from core.services.widget_dokument import pak

    for luft in (True, False):
        doc = pak("<p>hej</p>", titel="T", luft=luft)
        assert doc.startswith("<!doctype html>")
        assert "default-src 'none'" in doc


def test_guarden_pakker_html_uden_luft():
    """Guardens `html`-type skal bruge den luftfri pakning, ikke widget'ens."""
    from core.services.jarvis_ui_guard import normalisér

    tekst = '```jarvis-ui\n{"type": "html", "title": "F", "html": "<p>hej</p>"}\n```'
    ud = normalisér(tekst)
    assert "padding:0" in ud
    assert "padding:12px" not in ud


# ── Palet (2/12-2026): dokumentet ejer variablerne, klienten sender dem ind ──

import json as _j
import re as _re
import shutil as _sh
import subprocess as _sp
from pathlib import Path as _P

from core.services.widget_dokument import PALET_FALLBACK, PALET_NOEGLER

_TOKENS = _P(__file__).resolve().parent.parent / "apps/jarvis-desk/src/styles/tokens.css"


def _root_blok() -> str:
    css = _TOKENS.read_text(encoding="utf-8")
    return css[css.index(":root {"): css.index("}", css.index(":root {"))]


def _tok(blok: str, navn: str) -> str:
    m = _re.search(rf"^\s*{_re.escape(navn)}\s*:\s*([^;]+);", blok, _re.M)
    assert m, f"{navn} mangler i tokens.css"
    return m.group(1).strip()


def test_palet_fallback_staar_i_root_og_matcher_tokens_css():
    d = pak("<p>x</p>", luft=False)
    rod = d[d.index(":root"): d.index("}", d.index(":root"))]
    blok = _root_blok()
    forventet = {
        "--accent": _tok(blok, "--accent"),
        "--accent-text": _tok(blok, "--accent-text"),
        "--on-accent": _tok(blok, "--on-accent"),
        "--fg": _tok(blok, "--fg-1"),
        "--fg-2": _tok(blok, "--fg-2"),
        "--bg": _tok(blok, "--bg-0"),
        "--bg-2": _tok(blok, "--bg-2"),
        "--line": _tok(blok, "--line"),
        "--radius": _tok(blok, "--radius-md"),
    }
    for navn, vaerdi in forventet.items():
        assert f"{navn}:{vaerdi};" in rod, f"{navn}:{vaerdi} mangler i dokumentets :root"
        assert PALET_FALLBACK[navn] == vaerdi


def _node_palet(beskeder: list) -> dict:
    """Koerer dokumentets EGET lytter-script mod en falsk window/document."""
    d = pak("<p>x</p>", luft=False)
    scripts = _re.findall(r"<script>(.*?)</script>", d, _re.S)
    palet = next(s for s in scripts if "jarvis-palet" in s)
    harness = (
        "var sat={};var lyt=[];"
        "var window={addEventListener:function(t,f){lyt.push(f)}};"
        "var document={addEventListener:function(){},documentElement:{style:{setProperty:function(k,v){sat[k]=v}}}};"
        + palet
        + f"var B={_j.dumps(beskeder)};B.forEach(function(b){{lyt.forEach(function(f){{f({{data:b}})}})}});"
        "console.log(JSON.stringify(sat));"
    )
    ud = _sp.run(["node", "-e", harness], capture_output=True, text=True, timeout=20)
    assert ud.returncode == 0, ud.stderr
    return _j.loads(ud.stdout)


@pytest.mark.skipif(_sh.which("node") is None, reason="node mangler")
def test_palet_besked_saetter_kun_kendte_noegler_med_farveværdi():
    ok = _node_palet([{"type": "jarvis-palet", "vaerdier": {"--accent": "#a07feb", "--line": "rgba(1, 2, 3, 0.5)"}}])
    assert ok == {"--accent": "#a07feb", "--line": "rgba(1, 2, 3, 0.5)"}


@pytest.mark.skipif(_sh.which("node") is None, reason="node mangler")
@pytest.mark.parametrize("besked", [
    {"type": "jarvis-palet", "vaerdier": {"--evil": "#fff"}},                       # ukendt nøgle
    {"type": "jarvis-palet", "vaerdier": {"--radius": "#fff"}},                     # ikke i klient-listen
    {"type": "jarvis-palet", "vaerdier": {"--accent": "red"}},                      # ikke en farve
    {"type": "jarvis-palet", "vaerdier": {"--accent": "url(http://x)"}},
    {"type": "jarvis-palet", "vaerdier": {"--accent": "#fff; background:url(x)"}},  # CSS-indsprøjtning
    {"type": "jarvis-palet", "vaerdier": {"--accent": "rgb(0,0,0); } body{x:y"}},
    {"type": "jarvis-palet", "vaerdier": {"--accent": 5}},
    {"type": "andet", "vaerdier": {"--accent": "#fff"}},                            # forkert type
    "#fff",
])
def test_palet_besked_med_ukendt_noegle_eller_ikke_farve_aendrer_intet(besked):
    assert _node_palet([besked]) == {}


@pytest.mark.skipif(_sh.which("node") is None, reason="node mangler")
def test_palet_besked_som_json_streng_virker_til_mobilen():
    ok = _node_palet([_j.dumps({"type": "jarvis-palet", "vaerdier": {"--accent": "#a07feb"}})])
    assert ok == {"--accent": "#a07feb"}
    assert _node_palet(["{ikke json"]) == {}
