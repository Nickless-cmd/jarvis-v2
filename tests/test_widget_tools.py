"""`vis_widget`: pakker, gemmer som VEDHAEFTNING, og laegger den i traaden.

Den vigtigste test er `test_uden_attachment_id_er_det_en_FEJL`. En widget uden
vedhaeftning kan ingen klient hente, og en post paa turen ville love en flade
der ikke kan vises — en tom rude i stedet for en fejl han kan handle paa.

`test_html_rejser_IKKE_i_resultatet` daekker det andet valg: resultater
afkortes (`block.resultAfkortet`) og lander i transkriptet, saa en widget i
resultatet ville baade blive skaaret midt over og koste sin plads i hver
senere prompt.
"""

from __future__ import annotations

import pytest

from core.tools.widget_tools import _exec_vis_widget

_FRAG = "<table><tr><td>94,2</td></tr></table>"


@pytest.fixture(autouse=True)
def _autoriseret_destination(monkeypatch):
    """En samtale at vise fladen i — ellers afvises kaldet FOER valideringen.

    Destinationen afgoeres foer der pakkes (8/12-2026), saa en test uden
    samtale maaler gaten og ikke widgetten. Den test der bevidst maaler
    «ingen destination» overstyrer denne patch i sin egen krop.
    """
    monkeypatch.setattr(
        "core.services.session_context_resolve.aktiv_session_id",
        lambda standard="": "chat-test",
    )


@pytest.fixture
def rig(monkeypatch, tmp_path):
    import core.tools.widget_tools as W

    monkeypatch.setattr(W, "_widget_dir", lambda: tmp_path / "widgets")
    fanget: dict[str, list] = {"registreret": [], "noteret": []}
    monkeypatch.setattr(
        "core.services.attachment_service.register_generated_media",
        lambda **kw: (fanget["registreret"].append(kw), "att-w1")[1],
    )
    monkeypatch.setattr(
        "core.services.published_files.note",
        lambda turn_id, **kw: fanget["noteret"].append((turn_id, kw)),
    )
    return fanget


def test_den_pakker_gemmer_og_leverer(rig, tmp_path):
    ud = _exec_vis_widget({"html": _FRAG, "titel": "cache",
                           "_runtime_turn_id": "t1", "_runtime_tool_use_id": "tu-3"})
    assert ud["status"] == "ok" and ud["attachment_id"] == "att-w1"
    filer = list((tmp_path / "widgets").iterdir())
    assert len(filer) == 1 and filer[0].suffix == ".html"
    doc = filer[0].read_text(encoding="utf-8")
    # Serverens CSP SKAL staa i den gemte fil — det er det lag begge klienter deler.
    assert "default-src 'none'" in doc and _FRAG in doc
    assert rig["registreret"][0]["mime_type"] == "text/html"


def test_html_rejser_IKKE_i_resultatet(rig):
    """Resultatet maa kun baere en reference. HTML i resultatet ville blive
    afkortet OG lande i hver senere prompt."""
    ud = _exec_vis_widget({"html": _FRAG, "_runtime_tool_use_id": "tu"})
    assert _FRAG not in str(ud)
    assert "<table" not in str(ud)
    assert ud["attachment_id"] == "att-w1"


def test_tool_use_id_foelger_med(rig):
    _exec_vis_widget({"html": _FRAG, "_runtime_turn_id": "t1", "_runtime_tool_use_id": "tu-3"})
    turn_id, kw = rig["noteret"][0]
    assert turn_id == "t1"
    assert kw["tool_use_id"] == "tu-3", "ankeret mangler — fladen lander bagest"
    assert kw["mime_type"] == "text/html"


def test_uden_attachment_id_er_det_en_FEJL(monkeypatch, tmp_path):
    """Ingen klient kan hente en widget uden vedhaeftning. En post paa turen
    ville love en flade der ikke kan vises."""
    import core.tools.widget_tools as W

    monkeypatch.setattr(W, "_widget_dir", lambda: tmp_path / "w")
    monkeypatch.setattr(
        "core.services.attachment_service.register_generated_media",
        lambda **kw: "",
    )
    noteret: list = []
    monkeypatch.setattr("core.services.published_files.note",
                        lambda *a, **k: noteret.append(1))
    ud = _exec_vis_widget({"html": _FRAG, "_runtime_tool_use_id": "tu"})
    assert ud["status"] == "error" and "kan derfor ikke vises" in ud["error"]
    assert noteret == [], "intet maa laegges paa turen naar fladen ikke kan vises"


def test_uden_samtale_siger_HVORFOR_og_lover_ikke_et_forsoeg_mere(monkeypatch, tmp_path):
    """Et baggrundsrun har ingen samtale — og det er ikke en fejl der går over.

    Målt 19/11-2026: morgenbriefen kaldte `vis_widget` 16 gange i træk, fordi
    beskeden sagde «prøv igen» om en strukturel årsag. Et forsøg mere giver
    præcis samme svar, så beskeden må sige hvad der faktisk er galt.
    """
    import core.tools.widget_tools as W

    monkeypatch.setattr(W, "_widget_dir", lambda: tmp_path / "w")
    monkeypatch.setattr(
        "core.services.attachment_service.register_generated_media",
        lambda **kw: "",
    )
    monkeypatch.setattr(
        "core.services.session_context_resolve.aktiv_session_id",
        lambda standard="": "",
    )
    noteret: list = []
    monkeypatch.setattr("core.services.published_files.note",
                        lambda *a, **k: noteret.append(1))

    ud = _exec_vis_widget({"html": _FRAG, "_runtime_tool_use_id": "tu"})

    assert ud["status"] == "error"
    tekst = ud["error"].lower()
    assert "proev igen" not in tekst and "prøv igen" not in tekst, (
        "beskeden lover et forsoeg mere om en aarsag der er strukturel"
    )
    assert "ingen aktiv samtale" in tekst, "aarsagen skal staa i beskeden"
    assert "tekst" in tekst, "den skal sige hvad han kan gøre i stedet"
    # 8/12-2026: der skrives INGEN fil. Foer blev HTML'en pakket og gemt FOER
    # destinationen blev afgjort, saa hvert rutine-kald efterlod en foraeldroes
    # fil i shared/generated/widgets. Uden en traad er der ingen visning at
    # gemme til, og svaret skal sige det med det samme.
    assert "path" not in ud, "der maa ikke gemmes en fil uden en destination"
    assert not (tmp_path / "w").exists(), "der blev skrevet en foraeldroes fil"
    assert ud.get("retryable") is False, "udfaldet skal vaere ikke-retrybart"
    assert noteret == []


def test_registrering_der_fejler_MED_en_samtale_siger_det(monkeypatch, tmp_path):
    """Modsat: her findes samtalen, saa det er registreringen der svigtede."""
    import core.tools.widget_tools as W

    monkeypatch.setattr(W, "_widget_dir", lambda: tmp_path / "w")
    monkeypatch.setattr(
        "core.services.attachment_service.register_generated_media",
        lambda **kw: "",
    )
    monkeypatch.setattr(
        "core.services.session_context_resolve.aktiv_session_id",
        lambda standard="": "chat-abc",
    )
    monkeypatch.setattr("core.services.published_files.note", lambda *a, **k: None)

    ud = _exec_vis_widget({"html": _FRAG, "_runtime_tool_use_id": "tu"})

    assert ud["status"] == "error"
    assert "ingen aktiv samtale" not in ud["error"]
    assert "vedhaeftning" in ud["error"] or "vedhæftning" in ud["error"]


@pytest.mark.parametrize("html,maerke", [
    ("", "tom"),
    ("<!doctype html><html><body>x</body></html>", "FRAGMENT"),
    ("x" * (256 * 1024 + 1), "hoejst"),
])
def test_en_daarlig_html_siger_HVAD_der_er_galt(rig, html, maerke):
    ud = _exec_vis_widget({"html": html, "_runtime_tool_use_id": "tu"})
    assert ud["status"] == "error" and maerke in ud["error"]
    assert rig["noteret"] == []


def test_vaerktoejet_er_registreret_OG_i_dispatch():
    import core.tools.simple_tools as st
    from core.tools.simple_tools import get_tool_definitions

    navne = {(d.get("function") or d).get("name") for d in (get_tool_definitions() or [])}
    assert "vis_widget" in navne
    tabeller = [v for v in vars(st).values()
                if isinstance(v, dict) and "vis_graf" in v]
    assert any("vis_widget" in t for t in tabeller), "annonceret men ikke kaldbar"


def test_prompten_og_pinned_saettet_er_enige():
    from core.services.prompt_sections.output_discipline import (
        _output_discipline_instruction,
    )
    from core.services.tool_tagger import get_pinned_set, invalidate_cache

    invalidate_cache()
    tekst = _output_discipline_instruction(strength="strong")
    assert "vis_widget" in tekst
    assert "vis_widget" in get_pinned_set(), (
        "prompten beder om vis_widget, men det er ikke pinned — routeren sender "
        "70-97 af ~494 vaerktoejer"
    )


# --- autoritativ datahydrering (8/12-2026, Bjoern) ------------------------
#
# Kontrakten er ikke «data kommer med». Den er at data ankommer som DATA:
# JSON i et ikke-eksekverbart script-tag, bundet serverside FOER pakning.
# Testene her beviser baade vejen og graensen.


def test_data_rejser_som_json_og_ikke_som_markup(rig, tmp_path):
    """Et HTML-fragment i en datavaerdi skal blive en STRENG i et objekt —
    aldrig markup i dokumentet."""
    ond = '<img src=x onerror="alert(1)">'
    ud = _exec_vis_widget({
        "html": "<p>hej</p>",
        "data": {"note": ond, "tal": 7},
        "_runtime_tool_use_id": "tu-d",
    })
    assert ud["status"] == "ok", ud
    doc = next((tmp_path / "widgets").iterdir()).read_text(encoding="utf-8")
    # Tagget findes, og det er application/json — ikke eksekverbart.
    assert 'type="application/json" id="jarvis-data"' in doc
    # Den raa markup maa IKKE staa i dokumentet.
    assert ond not in doc
    # Men vaerdien skal vaere der, escaped, saa JSON.parse giver den tilbage.
    import json as _j
    start = doc.index('id="jarvis-data">') + len('id="jarvis-data">')
    slut = doc.index("</script>", start)
    data = _j.loads(doc[start:slut].replace("<\\/", "</"))
    assert data["note"] == ond and data["tal"] == 7


def test_en_data_streng_kan_ikke_lukke_script_tagget(rig, tmp_path):
    """`</script` inde i en JSON-streng lukker tagget i HTML-parseren, uanset
    at JSON selv er ligeglad. Det er breakout-vejen, og den skal vaere lukket."""
    ud = _exec_vis_widget({
        "html": "<p>x</p>",
        "data": {"faelde": "</script><script>alert(1)</script>"},
        "_runtime_tool_use_id": "tu-x",
    })
    assert ud["status"] == "ok", ud
    doc = next((tmp_path / "widgets").iterdir()).read_text(encoding="utf-8")
    # Praecis ÉT script-tag af application/json-typen; ingen ekstra script-start.
    assert doc.count('<script type="application/json"') == 1
    assert "<script>alert(1)</script>" not in doc
    # `<` escaperes til `\u003c` — gyldig JSON, og HTML-parseren ser intet `<`.
    assert "\\u003c/script" in doc


def test_en_html_kommentar_i_data_giver_stadig_gyldig_json(rig, tmp_path):
    """Regression (GPT 8/12-2026): `<!--` i en datavaerdi blev escapt til
    `<\\!--`, og `\\!` er IKKE en gyldig JSON-escape — JSON kender kun
    \" \\\\ \\/ \\b \\f \\n \\r \\t og \\uXXXX. Hele tagget blev dermed ugyldigt
    og `JSON.parse` kastede i klienten, saa fladen stod tom uden en synlig grund.
    """
    import json as _j

    kommentar = "<!-- aabner en kommentar midt i data"
    ud = _exec_vis_widget({
        "html": "<p>x</p>",
        "data": {"kommentar": kommentar, "efter": 1},
        "_runtime_tool_use_id": "tu-k",
    })
    assert ud["status"] == "ok", ud
    doc = next((tmp_path / "widgets").iterdir()).read_text(encoding="utf-8")
    start = doc.index('id="jarvis-data">') + len('id="jarvis-data">')
    slut = doc.index("</script>", start)
    raa = doc[start:slut]
    # Ingen ugyldig escape i tagget — `\!` maa ikke optraede nogen steder.
    assert "\\!" not in raa
    # Og tagget SKAL kunne parses: det er hele pointen.
    data = _j.loads(raa)
    assert data["kommentar"] == kommentar
    assert data["efter"] == 1


def test_en_reference_bindes_gennem_den_eksisterende_port(rig, tmp_path):
    """`{ref:<tool_use_id>.<sti>}` skal loeses mod tool-resultatet fra SAMME
    tur — gennem `_bind_indhold`, ikke en ny mekanisme."""
    from core.services import tool_result_binding_store as B

    B.registrer("tur-1", "tu-9", {"rows": [{"antal": 42}]})
    ud = _exec_vis_widget({
        "html": "<p>x</p>",
        "data": {"antal": "{ref:tu-9.rows[0].antal}"},
        "_runtime_turn_id": "tur-1",
        "_runtime_tool_use_id": "tu-own",
    })
    assert ud["status"] == "ok", ud
    doc = next((tmp_path / "widgets").iterdir()).read_text(encoding="utf-8")
    assert '"antal":42' in doc.replace(" ", "")


def test_en_uoploeselig_reference_afvises_foer_fladen_bygges(rig, tmp_path):
    """En widget der tegner med en reference der ikke blev loest, viser et tal
    fra en anden kilde end den paastaaede. Det maa vaere en fejl, ikke en tom rude."""
    ud = _exec_vis_widget({
        "html": "<p>x</p>",
        "data": {"antal": "{ref:findes-ikke.tal}"},
        "_runtime_turn_id": "tur-uden",
        "_runtime_tool_use_id": "tu-own",
    })
    assert ud["status"] == "error" and ud.get("retryable") is False
    assert "autoritative kilde" in ud["error"]
    # Ingen fil maa vaere skrevet: fladen blev afvist FOER pakning.
    assert not (tmp_path / "widgets").exists() or not list((tmp_path / "widgets").iterdir())


def test_uden_data_er_dokumentet_uforandret(rig, tmp_path):
    """Regression: en widget uden data skal ikke faa et tomt data-tag."""
    ud = _exec_vis_widget({"html": "<p>kun html</p>", "_runtime_tool_use_id": "tu"})
    assert ud["status"] == "ok", ud
    doc = next((tmp_path / "widgets").iterdir()).read_text(encoding="utf-8")
    assert "jarvis-data" not in doc


def test_identical_live_widgets_in_one_run_have_distinct_instances(rig, tmp_path):
    import json
    import re

    args = {"html": _FRAG, "live": {"kilde": "system"}, "_runtime_run_id": "same-run"}
    assert _exec_vis_widget(args)["status"] == "ok"
    assert _exec_vis_widget(args)["status"] == "ok"
    docs = [p.read_text() for p in (tmp_path / "widgets").iterdir()]
    descriptors = [json.loads(re.search(r'id="jarvis-live">([^<]*)</script>', doc)[1]) for doc in docs]
    assert len({d["instans"] for d in descriptors}) == 2
