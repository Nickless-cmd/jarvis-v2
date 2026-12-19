"""Vagt: ``jarvis-ui``-blokke skal have korrekt form og gyldig JSON.

Målt 24/10-2026 (Bjørn): tre svar i træk fejlede i chatview. Årsagen var min
tekst, ikke rendereren — og de to fejl kræver hver sin kontrol:

1. ``],"}"`` i stedet for ``]}`` (besked 220068). Syntaksfejl; JSON'en kan
   repareres, men beskeden havde OGSÅ 2 values til 3 kolonner, så den blev
   degraderet til ærlig tekst i stedet for en flade der dropper en række.
2. Gyldig JSON skrevet på SAMME LINJE som fence-markøren (besked 220247).
   Her siger enhver datavalidering «OK» — men i CommonMark bliver hele
   resten af linjen en del af info-stringen, så rendereren ikke ser sproget
   ``jarvis-ui`` og falder tilbage til rå kode. Formen skal normaliseres
   FØR dataene valideres; ellers ser vagten ikke fejlen.
"""

from __future__ import annotations

import json
import re

from core.services.jarvis_ui_guard import normalisér

# Den faktiske tekst fra besked 220068 — syntaksfejl OG skæv values-længde.
FRA_220068 = (
    '{"type":"comparison","title":"Tre veje til svaret","columns":'
    '["Kilde","Hvad den giver","Hvor sikker"],"rows":[{"label":"Egne data",'
    '"values":["hvad der faktisk adskiller mine gode svar fra mine dårlige",'
    '"høj — jeg har 100+ svar og du har udpeget det rigtige"],"},'
    '{"label":"Offentlige prompts","values":["konkrete formuleringer fra andre '
    'systemer","middel — de er reverse-engineerede, ikke officielle"]},'
    '{"label":"Model-sammenligning","values":["hvad der er fælles for modeller '
    'der føles som samtale","lav — jeg kan ikke skelne model fra prompt"]}]}'
)

# Den faktiske tekst fra besked 220247 — gyldig JSON, men inline på markøren.
FRA_220247_INLINE = (
    '{"type":"comparison","title":"Etikette eller påstand",'
    '"columns":["Etikette-overskrift","Påstands-overskrift"],"rows":['
    '{"label":"Eksempel","values":["«Vejret»","«Vejret — alt regnen kommer om '
    'natten»"]},{"label":"Hvad den lover","values":["et emne du skal finde '
    'pointen i","pointen, allerede i overskriften"]}]}'
)


def _blok(text: str) -> str:
    """Træk den normaliserede jarvis-ui-blok ud (uden fence-markører)."""
    start = text.find("```jarvis-ui\n")
    assert start >= 0, f"ingen normaliseret blok i: {text[:200]}"
    start += len("```jarvis-ui\n")
    slut = text.find("\n```", start)
    assert slut >= 0, "blokken er ikke lukket"
    return text[start:slut]


def test_inline_json_paa_markoerlinjen_normaliseres() -> None:
    """Fælden fra 220247: gyldig JSON, men formen gør at sproget ikke genkendes."""
    tekst = f"Før.\n\n```jarvis-ui {FRA_220247_INLINE} ```\n\nEfter."
    ny = normalisér(tekst)
    assert ny != tekst, "inline-formen skulle være ændret"
    indhold = _blok(ny)
    data = json.loads(indhold)
    assert data["type"] == "comparison"
    assert len(data["rows"]) == 2
    # Markøren skal stå alene på sin linje, JSON'en på den næste.
    assert "```jarvis-ui\n{" in ny


def test_korrekt_form_beroeres_ikke() -> None:
    """En blok der allerede er korrekt må ikke ændres — en vagt der rører
    gyldige svar er værre end den fejl den skulle fange."""
    tekst = f"Før.\n\n```jarvis-ui\n{FRA_220247_INLINE}\n```\n\nEfter."
    assert normalisér(tekst) == tekst


def test_skaev_values_paddes_frem_for_at_blive_raa_json() -> None:
    """220068 havde to fejl. Syntaksen rettes — og dataene kan også rettes.

    Målt 24/10-2026 (Bjørn: "]!!!!"): den gamle adfærd var at degradere til
    ```` ```text ```` med rå JSON, så læseren så `]` uden at vide hvad det var.
    En comparison med 2 values til 3 kolonner er entydigt rettbar: den
    manglende celle bliver «—», ikke usynlig. Tabellen bevares.
    """
    tekst = f"Før.\n\n```jarvis-ui\n{FRA_220068}\n```\n\nEfter."
    ny = normalisér(tekst)
    assert "```jarvis-ui" in ny, "en rettelig flade må ikke degraderes"
    assert "```text" not in ny, "rå JSON må aldrig havne i chatten"
    assert "Tre veje til svaret" in ny
    blok = re.search(r"```jarvis-ui\s*\n(.*?)```", ny, re.S)
    assert blok is not None
    data = json.loads(blok.group(1))
    assert len(data["columns"]) == 3
    for raekke in data["rows"]:
        assert len(raekke["values"]) == 3, "hver række skal have præcis én værdi pr. kolonne"


def test_uoprettelig_blok_fjernes_uden_at_vise_json() -> None:
    """Kan blokken ikke parses, skal den forsvinde — ikke blive en JSON-mur."""
    tekst = 'Før.\n\n```jarvis-ui\n{"type":"comparison","columns":["a"\n```\n\nEfter.'
    ny = normalisér(tekst)
    assert "```jarvis-ui" not in ny
    assert "```text" not in ny, "rå JSON i en kodeblok er præcis den mur vi fjerner"
    assert '"columns"' not in ny
    assert "kunne ikke vises" in ny
    assert ny.startswith("Før.") and ny.rstrip().endswith("Efter.")


def test_ingen_flader_giver_uændret_tekst() -> None:
    tekst = "Bare prosa.\n\nMed to afsnit."
    assert normalisér(tekst) == tekst


def test_fail_open_paa_tom_tekst() -> None:
    assert normalisér("") == ""


def test_manglende_celle_siger_at_den_mangler() -> None:
    """En pad'et celle må ikke se ud som indhold.

    Målt 24/10-2026 (Bjørn: «Du gjorde det igen!»): fjerde gang på én aften
    skrev jeg en comparison med 3 kolonner og 2 values. Vagten paddede med en
    stille ``—``, så tabellen SÅ komplet ud mens tredje kolonne var tom hele
    vejen ned — den tavse version af samme fejl. Markøren skal sige hvad den
    er, ellers kan fejlen hverken ses eller rettes.
    """
    tekst = (
        'Før.\n\n```jarvis-ui\n'
        '{"type":"comparison","title":"T","columns":["A","B","C"],'
        '"rows":[{"label":"x","values":["1","2"]}]}\n```\n\nEfter.'
    )
    ny = normalisér(tekst)
    blok = re.search(r"```jarvis-ui\n(.*?)\n```", ny, re.S)
    assert blok is not None
    values = json.loads(blok.group(1))["rows"][0]["values"]
    assert len(values) == 3
    assert values[2] == "— (mangler)", "en manglende celle skal navngive sig selv"
    assert values[2] != "—", "en stille bindestreg ser ud som om der stod noget"


# ── Skema-vagten (25/10-2026) ───────────────────────────────────────────────
# Målt: guarden validerede KUN comparison-længder. Rendereren kræver felter
# for alle seks typer og returnerer `null` når de mangler — blokken forsvandt
# sporløst, mens guarden sagde «OK». Disse tests låser hver sådan fejl.

from core.services.jarvis_ui_guard import _DEGRADERET, _diagnosticér  # noqa: E402


def _niveau(spec: dict) -> str:
    return _diagnosticér(spec)[0]


def test_stats_uden_value_ville_forsvinde_stille() -> None:
    """Rendereren filtrerer items uden `value` væk og viser intet."""
    tekst = (
        '```jarvis-ui\n'
        '{"type":"stats","title":"Tal","items":[{"label":"a","value":"1"},'
        '{"label":"b"}]}\n```'
    )
    ny = normalisér(tekst)
    assert _DEGRADERET not in ny, "ét brugbart item er nok til at fladen vises"
    assert '"b"' in ny


def test_stats_helt_uden_brugbare_items_degraderes() -> None:
    tekst = (
        '```jarvis-ui\n'
        '{"type":"stats","title":"Tal","items":[{"label":"a"}]}\n```'
    )
    assert _DEGRADERET in normalisér(tekst)


def test_choices_uden_prompt_degraderes() -> None:
    """Uden `prompt` kan knappen ikke sende noget — rendereren dropper den."""
    tekst = (
        '```jarvis-ui\n'
        '{"type":"choices","title":"Vælg","options":[{"label":"A"}]}\n```'
    )
    assert _DEGRADERET in normalisér(tekst)


def test_location_uden_adresse_og_koordinater_degraderes() -> None:
    tekst = '```jarvis-ui\n{"type":"location","title":"Her"}\n```'
    assert _DEGRADERET in normalisér(tekst)


def test_location_med_adresse_bevares() -> None:
    tekst = '```jarvis-ui\n{"type":"location","address":"Svendborg"}\n```'
    assert _DEGRADERET not in normalisér(tekst)


def test_callout_uden_indhold_degraderes() -> None:
    tekst = '```jarvis-ui\n{"type":"callout","tone":"info"}\n```'
    assert _DEGRADERET in normalisér(tekst)


def test_timeline_uden_title_degraderes() -> None:
    tekst = (
        '```jarvis-ui\n'
        '{"type":"timeline","title":"T","items":[{"time":"09:00"}]}\n```'
    )
    assert _DEGRADERET in normalisér(tekst)


def test_comparison_med_en_kolonne_degraderes() -> None:
    tekst = (
        '```jarvis-ui\n'
        '{"type":"comparison","title":"T","columns":["A"],'
        '"rows":[{"label":"x","values":["1"]}]}\n```'
    )
    assert _DEGRADERET in normalisér(tekst)


def test_ukendt_type_degraderes() -> None:
    tekst = '```jarvis-ui\n{"type":"diagram","title":"T"}\n```'
    assert _DEGRADERET in normalisér(tekst)


def test_tool_flade_med_navn_argumenter_og_knap_bevares() -> None:
    """Guard-bruddet: en handlende flade må ikke omskrives som ukendt type."""
    spec = {
        "type": "tool",
        "title": "Slå vejret op",
        "tool": "get_weather",
        "arguments": {"location": "Svendborg"},
        "label": "Hent vejret",
    }
    tekst = "```jarvis-ui\n" + json.dumps(spec, ensure_ascii=False) + "\n```"
    assert _diagnosticér(spec) == ("ok", [])
    assert normalisér(tekst) == tekst


def test_tool_flade_uden_toolnavn_degraderes() -> None:
    spec = {"type": "tool", "label": "Kør", "arguments": {}}
    assert _niveau(spec) == "død"


def test_row18_registreret_pilotvaerktoej_afvises_ikke() -> None:
    spec = {"type": "tool", "label": "Rutiner", "tool": "list_my_routines", "arguments": {}}
    assert _diagnosticér(spec) == ("ok", [])


def test_row18_utilgaengeligt_vaerktoej_afvises_ved_render() -> None:
    spec = {"type": "tool", "label": "Kør", "tool": "findes_ikke_xyz", "arguments": {}}
    niveau, fejl = _diagnosticér(spec)
    assert niveau == "død" and "utilgængeligt værktøj" in fejl[0]
    tekst = "```jarvis-ui\n" + json.dumps(spec) + "\n```"
    assert "findes_ikke_xyz" not in normalisér(tekst) or _DEGRADERET in normalisér(tekst)


def test_delvist_tab_bevarer_blokken_men_siger_det() -> None:
    """Et dårligt item af tre må ikke koste hele fladen — men tabet skal ses."""
    spec = {
        "type": "stats",
        "title": "Tal",
        "items": [{"label": "a", "value": "1"}, {"label": "b"}, {"label": "c", "value": "3"}],
    }
    niveau, fejl = _diagnosticér(spec)
    assert niveau == "delvis", "to gode items er stadig en læsbar flade"
    assert any("item 1" in f for f in fejl), "tabet skal navngives præcist"


def test_korrekt_blok_af_hver_type_beroeres_ikke() -> None:
    """Den negative kontrol: en gyldig flade må aldrig degraderes."""
    specifikationer = [
        {"type": "callout", "title": "T", "body": "B"},
        {"type": "stats", "title": "T", "items": [{"label": "a", "value": "1"}]},
        {"type": "timeline", "title": "T", "items": [{"title": "a", "status": "done"}]},
        {
            "type": "comparison", "title": "T", "columns": ["A", "B"],
            "rows": [{"label": "x", "values": ["1", "2"]}],
        },
        {"type": "choices", "title": "T", "options": [{"label": "a", "prompt": "p"}]},
        {"type": "location", "title": "T", "address": "Svendborg"},
    ]
    for spec in specifikationer:
        tekst = "```jarvis-ui\n" + json.dumps(spec, ensure_ascii=False) + "\n```"
        ny = normalisér(tekst)
        assert _DEGRADERET not in ny, f"{spec['type']} blev fejlagtigt degraderet"
        assert _niveau(spec) == "ok", f"{spec['type']} blev fejlagtigt markeret"


# ── Bar blok uden fence (målt 25/10-2026) ───────────────────────────────────
# Bjørn pastede en ``jarvis-ui {…}`` UDEN ```-hegn tilbage til mig og skrev
# «disse fejler stadig». Formen renderes som rå tekst, og ``normalisér`` ser
# den slet ikke — den leder efter fence-markøren. Det er den fejl brugeren
# faktisk ser, så den skal kunne opdages.

_GOD_BLOK = (
    '{"type":"timeline","title":"T","items":'
    '[{"time":"09:21","title":"A","detail":"d","status":"done"}]}'
)


def test_bar_blok_uden_fence_opdages() -> None:
    from core.services.jarvis_ui_guard import fejl_i_flader

    fejl = fejl_i_flader("Prosa her.\n\njarvis-ui " + _GOD_BLOK)
    assert fejl, "en bar jarvis-ui-blok skal opdages — den vises som rå tekst"
    assert "uden ```-hegn" in fejl[0]


def test_bar_blok_med_defekt_json_opdages() -> None:
    from core.services.jarvis_ui_guard import fejl_i_flader

    fejl = fejl_i_flader('Prosa.\n\njarvis-ui {"type":"timeline",,}')
    assert fejl
    assert "kan ikke parses" in fejl[0]


def test_korrekt_fence_giver_ingen_fejl() -> None:
    from core.services.jarvis_ui_guard import fejl_i_flader

    assert fejl_i_flader("Prosa.\n\n```jarvis-ui\n" + _GOD_BLOK + "\n```\n") == []


def test_omtale_af_jarvis_ui_i_prosa_giver_ingen_fejl() -> None:
    """En vagt der fælder sin egen omtale er værre end ingen vagt."""
    from core.services.jarvis_ui_guard import fejl_i_flader

    assert fejl_i_flader("Jeg skrev en jarvis-ui-blok i svaret.") == []
    assert fejl_i_flader("Blokken hedder ```jarvis-ui og den virker.") == []


def test_doed_blok_giver_fejl_med_feltnavn() -> None:
    """Diagnosen skal navngive feltet — ellers kan den ikke rettes."""
    from core.services.jarvis_ui_guard import fejl_i_flader

    fejl = fejl_i_flader('Prosa.\n\n```jarvis-ui\n{"type":"timeline","title":"T","items":[]}\n```\n')
    assert fejl
    assert "timeline" in fejl[0]


def test_control_uden_slider_er_doed_ikke_ok() -> None:
    """Guarden skal måle det SAMME som rendereren.

    MÅLT 14/11-2026: guarden talte tekstfelter som «brugbare» og erklærede en
    control med kun tekst for «ok». Begge renderere kræver mindst én slider
    (`fields.some(f => f.kind === 'slider')`) og returnerer `null` uden den.
    Resultatet var en grøn vagt over en død flade — brugeren så ingenting, og
    intet i loggen sagde det. Testen fejler på den gamle kode.
    """
    from core.services.jarvis_ui_guard import _diagnosticér

    kun_tekst = {"type": "control", "fields": [{"kind": "text", "text": "hej"}]}
    niveau, fejl = _diagnosticér(kun_tekst)
    assert niveau == "død"
    assert any("slider" in f for f in fejl)

    tom = {"type": "control", "fields": []}
    assert _diagnosticér(tom)[0] == "død"


def test_control_med_slider_er_ok_og_bevarer_bind() -> None:
    """Den form prompten beder om må ikke degraderes af normaliseringen.

    Uden denne gren faldt typen til «ukendt flade-type», som kæder til et helt
    modelkald der omskriver slideren til `choices` — funktionen forsvinder
    lydløst, og fladen ser stadig rigtig ud.
    """
    import json

    from core.services.jarvis_ui_guard import _diagnosticér, normalisér

    spec = {
        "type": "control",
        "title": "Styrke",
        "fields": [
            {"kind": "slider", "bind": "styrke", "label": "Styrke", "min": 0, "max": 10, "step": 1, "value": 5},
            {"kind": "text", "text": "Værdi: {styrke}"},
        ],
    }
    assert _diagnosticér(spec) == ("ok", [])

    blok = "```jarvis-ui\n" + json.dumps(spec, ensure_ascii=False) + "\n```"
    ud = normalisér(blok)
    assert '"control"' in ud
    assert "styrke" in ud


# ── DIL lag 1: server-side data-binding ──────────────────────────────────────


def _progress_med_ref(reference: str) -> str:
    return (
        '```jarvis-ui\n'
        '{"type":"progress","items":[{"label":"Pris","value":"'
        + reference
        + '"}]}\n```'
    )


def test_ref_erstattes_med_native_skalar_foer_validering() -> None:
    tekst = _progress_med_ref("{ref:call_1.data.price}")

    ud = normalisér(
        tekst,
        tool_results={"call_1": {"data": {"price": 6.91}}},
    )

    data = json.loads(_blok(ud))
    assert data["items"][0]["value"] == 6.91
    assert isinstance(data["items"][0]["value"], float)


def test_uloest_ref_er_haard_fejl_med_fuld_diagnostik() -> None:
    from core.services.jarvis_ui_guard import fejl_i_flader

    reference = "{ref:missing.data.price}"
    tekst = _progress_med_ref(reference)
    fejl = fejl_i_flader(tekst, tool_results={})
    ud = normalisér(tekst, tool_results={})

    assert fejl
    assert "nodePath=$.items[0]" in fejl[0]
    assert "property=value" in fejl[0]
    assert f"reference={reference}" in fejl[0]
    assert "resultat" in fejl[0]
    assert "— (mangler)" not in ud
    assert '"value":""' not in ud
    assert _DEGRADERET in ud


def test_ref_til_ikke_skalar_afvises() -> None:
    from core.services.jarvis_ui_guard import fejl_i_flader

    reference = "{ref:call_1.data}"
    tekst = _progress_med_ref(reference)
    resultater = {"call_1": {"data": {"price": 6.91}}}

    fejl = fejl_i_flader(tekst, tool_results=resultater)
    ud = normalisér(tekst, tool_results=resultater)

    assert fejl
    assert "ikke en skalar" in fejl[0]
    assert _DEGRADERET in ud


def test_ref_bevarer_decimalpraecision_uden_lokalisering() -> None:
    tekst = _progress_med_ref("{ref:call_1.values[0]}")

    ud = normalisér(tekst, tool_results={"call_1": {"values": [6.91]}})

    assert '"value": 6.91' in ud
    assert "6,91" not in ud
    assert json.loads(_blok(ud))["items"][0]["value"] == 6.91


def test_stille_reparationer_rapporteres_til_korrektionsrunden() -> None:
    from core.services.jarvis_ui_guard import fejl_i_flader

    reparerbar_json = (
        '```jarvis-ui\n'
        '{"type":"comparison","columns":["A","B"],'
        '"rows":[{"label":"x","values":["1","2",]}]}\n```'
    )
    skaev_laengde = (
        '```jarvis-ui\n'
        '{"type":"comparison","columns":["A","B"],'
        '"rows":[{"label":"x","values":["1"]}]}\n```'
    )
    delvist_tab = (
        '```jarvis-ui\n'
        '{"type":"stats","items":[{"label":"a","value":"1"},'
        '{"label":"b"}]}\n```'
    )

    assert any("json repareret" in f for f in fejl_i_flader(reparerbar_json))
    assert any("længder repareret" in f for f in fejl_i_flader(skaev_laengde))
    assert any("delvist tab" in f for f in fejl_i_flader(delvist_tab))


# --- html-typen (2/12-2026, Bjørn: «Giv DIL en html-type som widget kan») ---

def test_html_er_utilgaengelig_ogsaa_for_aeldre_klienter():
    """CSP forhindrer ikke iframe-navigation; send derfor ikke HTML til klienter."""
    from core.services.jarvis_ui_guard import normalisér

    blok = {"type": "html", "title": "Test", "html": "<div>hej</div>"}
    tekst = "```jarvis-ui\n" + json.dumps(blok) + "\n```"
    ud = normalisér(tekst, run_id="test-html-pak")

    assert 'hej' not in ud
    assert '<div>' not in ud
    assert 'jarvis-ui' not in ud


def test_html_uden_indhold_er_doed():
    """En tom html-blok er en tom iframe — samme tavse fallback som en tom beholder."""
    from core.services.jarvis_ui_guard import _diagnosticér

    niveau, fejl = _diagnosticér({"type": "html", "html": "   "})
    assert niveau == "død"
    assert any("mangler" in f for f in fejl)


def test_html_med_helt_dokument_afvises():
    """Et helt dokument ville bære sin EGEN head og dermed sin egen (manglende) CSP."""
    from core.services.jarvis_ui_guard import _diagnosticér

    niveau, fejl = _diagnosticér({
        "type": "html",
        "html": "<!doctype html><html><body>x</body></html>",
    })
    assert niveau == "død"
    assert any("pakkes" in f for f in fejl)


def test_control_slider_uden_for_loftet_er_doed() -> None:
    """En slider der ligger uden for de 8 viste felter er en DØD flade.

    MÅLT 4/12-2026: guarden talte alle felter da den afgjorde om der var lokal
    state, men rendereren klipper til 8 FØRST (`list(raw.fields, 8)`) og kræver
    slideren blandt de overlevende. En slider som felt 9 gav derfor «delvis»
    her og `null` i klienten — grøn vagt, død flade. Testen fejler på den
    gamle kode.
    """
    from core.services.jarvis_ui_guard import _diagnosticér

    otte_tekst = [{"kind": "text", "text": f"linje {i}"} for i in range(8)]
    slider = {"kind": "slider", "bind": "x", "label": "X", "min": 0, "max": 10}

    niveau, fejl = _diagnosticér({"type": "control", "fields": otte_tekst + [slider]})
    assert niveau == "død"
    assert any("uden for" in f for f in fejl)

    # Inden for loftet (felt 8, nul-indekseret 7) skal den stadig leve.
    niveau, _ = _diagnosticér({"type": "control", "fields": otte_tekst[:7] + [slider]})
    assert niveau == "ok"


def test_form_bundet_felt_uden_for_loftet_er_doed() -> None:
    """Samme fejlform i `form`: rendereren klipper til 10 felter først.

    En formular hvor det eneste bundne felt ligger som felt 11 blev «delvis»
    her og `null` i klienten. Testen fejler på den gamle kode.
    """
    from core.services.jarvis_ui_guard import _diagnosticér

    ti_tekst = [{"kind": "text", "text": f"linje {i}"} for i in range(10)]
    slider = {"kind": "slider", "bind": "x", "label": "X", "min": 0, "max": 10}

    niveau, fejl = _diagnosticér({"type": "form", "fields": ti_tekst + [slider]})
    assert niveau == "død"
    assert any("uden for" in f for f in fejl)

    niveau, _ = _diagnosticér({"type": "form", "fields": ti_tekst[:9] + [slider]})
    assert niveau == "ok"
