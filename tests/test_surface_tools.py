"""`vaelg_flade` som værktøj: svaret skal være handlingsbart og aldrig vælte turen."""

import json

import pytest

from core.services.jarvis_ui_guard import _diagnosticér, _validér
from core.tools.surface_tools import (
    SURFACE_TOOL_DEFINITIONS,
    UDELADTE_FLADER,
    VALGBARE_FLADER,
    _byg_flade_blok,
    _exec_vaelg_flade,
)


def test_tool_is_registered_with_its_own_schema():
    names = [d["function"]["name"] for d in SURFACE_TOOL_DEFINITIONS]
    assert names == ["vaelg_flade"]
    params = SURFACE_TOOL_DEFINITIONS[0]["function"]["parameters"]
    assert params["required"] == ["opgave"]
    assert "none" in params["properties"]["opgave"]["enum"]


def test_executor_returns_the_tool_choice_for_numbers():
    out = _exec_vaelg_flade({"opgave": "numbers"})
    assert out["status"] == "ok"
    assert out["vaerktoej"] == "vis_graf"
    assert out["flade"] is None
    assert "Nævn ikke dette kald" in out["text"]


def test_executor_returns_native_surface_for_comparison():
    out = _exec_vaelg_flade({"opgave": "compare", "antal": 3, "delte_akser": 2})
    assert out["status"] == "ok"
    assert out["flade"] == "comparison"
    assert "jarvis-ui" in out["text"]


def test_executor_says_prose_when_thresholds_fail():
    out = _exec_vaelg_flade({"opgave": "compare", "antal": 2, "delte_akser": 1})
    assert out["status"] == "ok"
    assert out["valg"] == "prosa"
    assert "to fælles akser" in out["text"]


def test_executor_survives_garbage_input():
    """En gal payload giver «uafklaret» (ikke en undtagelse og ikke en falsk prosa-anbefaling, 25/12-2026)."""
    out = _exec_vaelg_flade({"opgave": None, "antal": "ikke-et-tal", "delte_akser": -5})
    assert out["status"] == "ok"
    assert out["valg"] == "uafklaret"


def test_executor_handles_missing_args_entirely():
    out = _exec_vaelg_flade({})
    assert out["status"] == "ok"
    assert out["valg"] == "uafklaret"


# --- fladen bygges af runtime (2/12-2026) ---------------------------------
#
# Målt før ændringen: modellen fulgte beslutningen i 131 af 140 kald, men
# skrev selv blokken bagefter. Nu kan runtime bygge den, så syntaksen ikke
# kan fejle — kun indholdet kan mangle felter.


def test_indhold_giver_den_faerdige_blok():
    out = _exec_vaelg_flade(
        {
            "opgave": "compare",
            "antal": 2,
            "delte_akser": 2,
            "indhold": {
                "title": "To veje",
                "columns": ["A", "B"],
                "rows": [{"label": "tid", "values": ["1 uge", "3 uger"]}],
            },
        }
    )
    assert out["status"] == "ok"
    assert out["flade"] == "comparison"
    blok = out["blok"]
    assert blok.startswith("```jarvis-ui\n")
    assert blok.rstrip().endswith("```")
    assert '"type": "comparison"' in blok
    # (2/12-2026) Blokken skal staa i `text`, ikke kun i `blok`. Maalt: executoren
    # byggede 2.712 tegn, men `format_tool_result_for_model` laeser `text` og
    # intet andet — modellen fik en instruks om at indsaette en blok den aldrig
    # modtog. Testen her værner at den faktisk bliver rakt videre.
    assert blok in out["text"]
    assert "indsæt blokken nedenfor ordret" in out["text"]


def test_modellen_kan_ikke_overskrive_fladetypen():
    """`type` ejes af runtime — ellers kan modellen erklære én flade og sende en anden."""
    out = _exec_vaelg_flade(
        {
            "opgave": "compare",
            "antal": 2,
            "delte_akser": 2,
            "indhold": {
                "type": "callout",
                "columns": ["A", "B"],
                "rows": [{"label": "tid", "values": ["1 uge", "3 uger"]}],
            },
        }
    )
    assert out["flade"] == "comparison"
    assert '"type": "comparison"' in out["blok"]
    assert '"type": "callout"' not in out["blok"]


def test_indhold_der_ikke_er_et_objekt_giver_grund_i_stedet_for_blok():
    out = _exec_vaelg_flade(
        {"opgave": "scan_numbers", "antal": 3, "indhold": ["ikke", "et", "objekt"]}
    )
    assert out["status"] == "ok"
    assert "blok" not in out
    assert "JSON-objekt" in out["blok_fejl"]


def test_prosa_valg_bygger_ingen_blok_selv_naar_indhold_foelger_med():
    out = _exec_vaelg_flade(
        {"opgave": "compare", "antal": 2, "delte_akser": 1, "indhold": {"title": "x"}}
    )
    assert out["valg"] == "prosa"
    assert "blok" not in out


def test_stats_bygges_med_sine_items():
    out = _exec_vaelg_flade(
        {
            "opgave": "scan_numbers",
            "antal": 3,
            "indhold": {
                "title": "Tal",
                "items": [
                    {"label": "median", "value": "211", "detail": "tegn"},
                    {"label": "p90", "value": "370", "detail": "tegn"},
                    {"label": "n", "value": "5.333", "detail": "maalinger"},
                ],
            },
        }
    )
    assert out["flade"] == "stats"
    assert '"type": "stats"' in out["blok"]
    assert '"median"' in out["blok"]


# --- Udvidet blokordforråd (18 af 21 bladtyper, 4/12-2026) ----------------

ALLE_BLADTYPER = frozenset(
    {
        "box",
        "callout",
        "chart",
        "choices",
        "code",
        "comparison",
        "control",
        "diff",
        "form",
        "html",
        "keyvalue",
        "location",
        "progress",
        "quote",
        "scene",
        "stats",
        "table",
        "tabs",
        "timeline",
        "tool",
        "tree",
        "gauge",
        "heatmap",
        "board",
        "checklist",
        "searchtable",
        "calendar",
        "network",
        "map",
        "sparkline",
        "statdelta",
        "emptystate",
        "citation",
        "followup",
        "agenda",
        "mapview",
        "image",
        "lottie",
        "youtube",
        "carousel",
        "icon",
        "badge",
        "list",
        "flashcard",
        "tooltip",
        "popover",
    }
)

NYE_FLADE_CASES: list[tuple[str, str, dict]] = [
    (
        "facts",
        "keyvalue",
        {
            "title": "Kørsel",
            "items": [
                {"key": "Model", "value": "gpt-5", "detail": "visible"},
                {"key": "Miljø", "value": "worktree"},
            ],
        },
    ),
    (
        "progress",
        "progress",
        {
            "title": "Dækning",
            "items": [
                {"label": "Tests", "value": 18, "max": 21, "detail": "86 %"},
            ],
        },
    ),
    (
        "quote",
        "quote",
        {
            "title": "Regel",
            "text": "En type der altid vælges forkert er værre end en der mangler.",
            "source": "Opgavebrief",
        },
    ),
    (
        "code",
        "code",
        {
            "title": "Guard-tjek",
            "path": "core/tools/surface_tools.py",
            "language": "python",
            "start": 10,
            "code": "def ok() -> bool:\n    return True",
        },
    ),
    (
        "table",
        "table",
        {
            "title": "Moduler",
            "columns": ["Fil", "Linjer"],
            "rows": [
                ["surface_tools.py", "530"],
                ["jarvis_ui_guard.py", "1756"],
            ],
        },
    ),
    (
        "chart",
        "chart",
        {
            "title": "Svartid",
            "kind": "line",
            "xLabels": ["Man", "Tir", "Ons"],
            "series": [{"name": "ms", "values": [120, 95, 110]}],
        },
    ),
    (
        "tree",
        "tree",
        {
            "title": "Struktur",
            "items": [
                {"name": "core", "kind": "dir", "depth": 0},
                {"name": "surface_tools.py", "kind": "file", "depth": 1, "note": "router"},
            ],
        },
    ),
    (
        "diff",
        "diff",
        {
            "title": "Skema-retning",
            "path": "core/tools/surface_tools.py",
            "old": "elements: [{text?}]",
            "new": "elements: [{label?}]",
        },
    ),
    (
        "control",
        "control",
        {
            "title": "Budget",
            "fields": [
                {"kind": "slider", "bind": "antal", "label": "Sæder", "min": 1, "max": 20, "step": 1, "value": 5},
                {"kind": "text", "text": "Pris: {antal * 29} kr"},
            ],
        },
    ),
    (
        "form",
        "form",
        {
            "title": "Konfiguration",
            "fields": [
                {"kind": "select", "bind": "plan", "label": "Plan", "options": ["Basis", "Pro"], "value": "Basis"},
                {"kind": "toggle", "bind": "cache", "label": "Brug cache", "value": True},
                {"kind": "text", "text": "Valgt: {plan}"},
            ],
        },
    ),
    (
        "gauge",
        "gauge",
        {
            "title": "Kvote",
            "items": [
                {"label": "Ugen", "value": 79, "max": 100, "detail": "af 100"},
            ],
        },
    ),
    (
        "heatmap",
        "heatmap",
        {
            "title": "Cache-hit",
            "xLabels": ["00", "06", "12"],
            "rows": [
                {"label": "man", "values": [10, 40, 90]},
                {"label": "tir", "values": [5, None, 70]},
            ],
        },
    ),
    (
        "board",
        "board",
        {
            "title": "Opgaver",
            "columns": [
                {"label": "paused", "items": [{"title": "Kortlæg"}]},
                {"label": "failed", "items": [{"title": "Dyk"}]},
                {"label": "pending", "items": [{"title": "Test"}]},
            ],
        },
    ),
    (
        "checklist",
        "checklist",
        {
            "title": "Tjek",
            "items": [
                {"label": "Punkt A", "checked": True},
                {"label": "Punkt B", "checked": False},
            ],
        },
    ),
    (
        "searchtable",
        "searchtable",
        {
            "title": "Søg",
            "columns": ["Navn", "Tal"],
            "rows": [["a", "1"], ["b", "2"]],
        },
    ),
    (
        "calendar",
        "calendar",
        {
            "title": "Møder",
            "year": 2026,
            "month": 12,
            "marks": [{"day": 19, "label": "Release"}],
        },
    ),
    (
        "network",
        "network",
        {
            "title": "Netværk",
            "nodes": [{"id": "api", "label": "API"}, {"id": "db", "label": "DB"}],
            "edges": [{"from": "api", "to": "db", "label": "læser"}],
        },
    ),
    (
        "map",
        "map",
        {
            "title": "Kort",
            "points": [
                {"label": "Her", "address": "København", "latitude": 55.6, "longitude": 12.5},
                {"label": "Der", "address": "Aarhus"},
            ],
        },
    ),
    (
        "sparkline",
        "sparkline",
        {
            "title": "Gnist",
            "items": [{"label": "Fart", "values": [10, 20, 30], "detail": "stigende"}],
        },
    ),
    (
        "statdelta",
        "statdelta",
        {
            "title": "Vækst",
            "items": [
                {"label": "Brug", "value": "1.234", "delta": "+4,2 %", "direction": "up"},
                {"label": "Fejl", "value": "3", "delta": "-1", "direction": "down"},
            ],
        },
    ),
    (
        "emptystate",
        "emptystate",
        {"title": "Tom", "body": "Ingen rækker endnu"},
    ),
    (
        "citation",
        "citation",
        {"title": "Kilder", "items": [{"source": "surface_tools.py", "quote": "Reglen"}]},
    ),
    (
        "followup",
        "followup",
        {
            "title": "Næste",
            "items": [
                {"label": "Kør testen", "prompt": "Kør testen"},
                {"label": "Vis diffen", "prompt": "Vis diffen"},
            ],
        },
    ),
    (
        "agenda",
        "agenda",
        {"title": "Dag", "items": [{"time": "09:30", "title": "Møde", "detail": "Med Mikkel"}]},
    ),
    (
        "mapview",
        "mapview",
        {
            "title": "Rute",
            "points": [
                {"label": "Her", "latitude": 55.6, "longitude": 12.5, "address": "København"},
                {"label": "Der", "latitude": 56.15, "longitude": 10.2},
            ],
            "route": ["Her", "Der"],
        },
    ),
    ("image", "image", {"title": "Billede", "src": "/x.png", "alt": "Et billede", "caption": "Tekst"}),
    ("lottie", "lottie", {"title": "Animation", "src": "/x.json", "loop": True}),
    ("youtube", "youtube", {"title": "Video", "video_id": "dQw4w9WgXcQ", "caption": "Tekst"}),
    ("carousel", "carousel", {"title": "Galleri", "items": [{"label": "Et", "detail": "Første"}]}),
    ("icon", "icon", {"title": "Ikon", "name": "check", "label": "Klar"}),
    ("badge", "badge", {"title": "Mærker", "items": [{"label": "OK", "tone": "success"}]}),
    ("list", "list", {"title": "Liste", "items": [{"label": "Et"}, {"label": "To", "detail": "Andet"}]}),
    ("flashcard", "flashcard", {"title": "Kort", "front": "Spørgsmål", "back": "Svar"}),
    ("tooltip", "tooltip", {"title": "Tip", "label": "Hvad?", "text": "Forklaring"}),
    ("popover", "popover", {"title": "Panel", "label": "Åbn", "body": "Indhold"}),
]

EKSISTERENDE_FLADE_PAYLOADS: dict[str, dict] = {
    "callout": {"tone": "warning", "title": "Pas på", "body": "Kun én risiko"},
    "stats": {"title": "Tal", "items": [{"label": "A", "value": "1"}]},
    "timeline": {"title": "Plan", "items": [{"title": "Trin 1", "status": "done"}]},
    "comparison": {"title": "Valg", "columns": ["A", "B"], "rows": [{"label": "Tid", "values": ["1d", "2d"]}]},
    "choices": {"title": "Næste", "options": [{"label": "Kør", "prompt": "Kør testen"}]},
    "location": {"title": "Kontor", "address": "Rådhuspladsen 1, København"},
    "scene": {
        "title": "Geometri",
        "fields": [{"kind": "slider", "bind": "v", "label": "Bredde", "min": 10, "max": 80, "value": 40}],
        "elements": [
            {"kind": "rect", "x": 10, "y": 20, "w": "{v}", "h": 15},
            {"kind": "text", "x": 10, "y": 15, "label": "Bredde: {v}"},
        ],
    },
    "html": {"title": "Kort", "html": "<div>Hej</div>"},
}


def _extract_json_from_blok(blok: str) -> dict:
    assert blok.startswith("```jarvis-ui\n"), blok
    assert blok.rstrip().endswith("```"), blok
    indre = blok[len("```jarvis-ui\n") : blok.rfind("```")].strip()
    return json.loads(indre)


def test_alle_bladtyper_er_enten_valgbare_eller_dokumenteret_udeladt():
    assert VALGBARE_FLADER | set(UDELADTE_FLADER) == ALLE_BLADTYPER
    assert VALGBARE_FLADER.isdisjoint(UDELADTE_FLADER)
    assert len(VALGBARE_FLADER) == 43
    assert set(UDELADTE_FLADER) == {"box", "tabs", "tool"}
    for flade, grund in UDELADTE_FLADER.items():
        assert grund.strip(), f"mangler begrundelse for udeladt flade: {flade}"


def test_skema_indeholder_alle_valgbare_og_ingen_udeladte():
    params = SURFACE_TOOL_DEFINITIONS[0]["function"]["parameters"]["properties"]
    enum = set(params["opgave"]["enum"])
    indhold_beskrivelse = _exec_vaelg_flade({"opgave": "catalog", "fladetype": "scene"})["text"]

    for opgave, flade, _ in NYE_FLADE_CASES:
        assert opgave in enum, f"{opgave} mangler i opgave-enum"
        assert f"{flade} {{" in _exec_vaelg_flade({"opgave": "catalog", "fladetype": flade})["text"], f"{flade} mangler i indhold-beskrivelsen"

    for udeladt in UDELADTE_FLADER:
        assert udeladt not in enum, f"udeladt type {udeladt} må ikke stå i opgave-enum"

    # Rettet uoverensstemmelse på scene: guard/klienter kræver `label`, ikke `text`.
    assert "text?" not in indhold_beskrivelse
    assert "label?" in indhold_beskrivelse


@pytest.mark.parametrize(("opgave", "forventet_flade", "indhold"), NYE_FLADE_CASES)
def test_ny_flade_vaelges_bygges_og_validerer_i_guarden(
    opgave: str, forventet_flade: str, indhold: dict
):
    out = _exec_vaelg_flade({"opgave": opgave, "indhold": indhold})
    assert out["status"] == "ok", out
    assert out["flade"] == forventet_flade, out
    assert out["valg"] == forventet_flade, out
    assert out["vaerktoej"] is None
    blok = out.get("blok")
    assert blok, f"ingen blok bygget for {opgave}: {out}"
    assert blok in out["text"]

    data = _extract_json_from_blok(blok)
    assert data["type"] == forventet_flade
    niveau, fejl = _diagnosticér(data)
    assert niveau == "ok", f"{forventet_flade} gav {niveau}: {fejl}"
    assert fejl == []
    ok, fejl_tekst = _validér(json.dumps(data, ensure_ascii=False))
    assert ok, fejl_tekst


def test_hver_valgbar_flade_validerer_rent_i_guarden():
    """Enhver type der annonceres i VALGBARE_FLADER SKAL godkendes med niveau 'ok' i guarden."""
    alle_payloads = dict(EKSISTERENDE_FLADE_PAYLOADS)
    for _opgave, flade, payload in NYE_FLADE_CASES:
        alle_payloads[flade] = payload
    assert set(alle_payloads) == VALGBARE_FLADER

    for flade, payload in alle_payloads.items():
        data = {**payload, "type": flade}
        niveau, fejl = _diagnosticér(data)
        assert niveau == "ok", f"{flade} validerede ikke rent i guarden: {niveau} {fejl}"


@pytest.mark.parametrize(
    ("opgave", "antal", "forventet_flade"),
    [
        ("facts", 2, "keyvalue"),
        ("progress", 1, "progress"),
        ("quote", 1, "quote"),
        ("code", 1, "code"),
        ("table", 2, "table"),
        ("chart", 2, "chart"),
        ("tree", 2, "tree"),
        ("diff", 1, "diff"),
        ("control", 1, "control"),
        ("form", 1, "form"),
        ("gauge", 1, "gauge"),
        ("heatmap", 2, "heatmap"),
        ("board", 2, "board"),
    ],
)
def test_ny_flade_uden_indhold_returnerer_router_beslutning(
    opgave: str, antal: int, forventet_flade: str
):
    out = _exec_vaelg_flade({"opgave": opgave, "antal": antal})
    assert out["status"] == "ok"
    assert out["flade"] == forventet_flade
    assert "blok" not in out
    assert f"«{forventet_flade}»" in out["text"]


@pytest.mark.parametrize(
    ("opgave", "antal"),
    [
        ("facts", 1),
        ("progress", 0),
        ("quote", 0),
        ("code", 0),
        ("table", 1),
        ("chart", 1),
        ("tree", 1),
        ("diff", 0),
        ("control", 0),
        ("form", 0),
        ("gauge", 0),
        ("heatmap", 1),
        ("board", 1),
    ],
)
def test_ny_flade_under_taerskel_giver_prosa(opgave: str, antal: int):
    out = _exec_vaelg_flade({"opgave": opgave, "antal": antal})
    assert out["status"] == "ok"
    assert out["flade"] is None
    assert out["valg"] == "prosa"
    assert "blok" not in out


def test_ny_flade_respekterer_allerede_vist():
    out = _exec_vaelg_flade({"opgave": "table", "antal": 5, "allerede_vist": True})
    assert out["status"] == "ok"
    assert out["flade"] is None
    assert out["valg"] == "prosa"
    assert "allerede vist" in out["text"]


@pytest.mark.parametrize(
    ("opgave", "daarligt_indhold"),
    [
        ("facts", {"items": [{"key": "A", "value": ""}]}),
        ("progress", {"items": [{"label": "A", "value": "ikke-et-tal", "max": 100}]}),
        ("progress", {"items": [{"label": "A", "value": 5, "max": 0}]}),
        ("quote", {"source": "Uden tekst"}),
        ("code", {"path": "a.py", "code": "   "}),
        ("table", {"columns": ["A", "B"], "rows": [["kun én celle"], ["også én"]]}),
        ("chart", {"series": [{"name": "s", "values": [42]}]}),
        ("tree", {"items": [{"name": "a", "depth": 99}, {"name": "b", "depth": 99}]}),
        ("diff", {"path": "a.py", "old": "", "new": ""}),
        ("control", {"fields": [{"kind": "text", "text": "ingen slider"}]}),
        ("form", {"fields": [{"kind": "select", "bind": "x", "label": "X", "options": ["kun én"]}]}),
    ],
)
def test_ugyldigt_indhold_for_ny_flade_afvises_af_guarden(opgave: str, daarligt_indhold: dict):
    out = _exec_vaelg_flade({"opgave": opgave, "antal": 3, "indhold": daarligt_indhold})
    assert out["status"] == "ok"
    assert "blok" not in out
    assert out.get("blok_fejl"), f"forventede blok_fejl for {opgave}: {out}"
    assert "opfylder ikke fladens skema" in out["blok_fejl"]


@pytest.mark.parametrize(
    "afvist_type",
    ["ukendt_type", "video", "markdown", "box", "tabs", "tool"],
)
def test_negativ_type_der_ikke_er_gyldig_i_router_eller_guard_kan_ikke_vaelges(afvist_type: str):
    """En type uden gyldig guard-/router-plads må aldrig kunne vælges eller bygges."""
    enum = SURFACE_TOOL_DEFINITIONS[0]["function"]["parameters"]["properties"]["opgave"]["enum"]
    assert afvist_type not in enum

    out = _exec_vaelg_flade(
        {"opgave": afvist_type, "antal": 3, "indhold": {"title": "Forsøg", "text": "hej"}}
    )
    assert out["status"] == "ok"
    assert out["flade"] is None
    assert out["valg"] in ("prosa", "uafklaret")        # ukendt type = «uafklaret» (aldrig en flade); aldrig bygget
    assert "blok" not in out

    if afvist_type not in UDELADTE_FLADER:
        # En type guarden slet ikke kender må heller ikke kunne bygges direkte.
        ok, _ = _validér(json.dumps({"type": afvist_type, "title": "Forsøg"}))
        assert not ok
        blok, fejl = _byg_flade_blok(afvist_type, {"title": "Forsøg"})
        assert blok is None
        assert "ukendt flade-type" in fejl


def test_scene_text_element_skema_matcher_guarden():
    """Guarden og begge klienter kræver `label` (ikke `text`) på scene-text-elementer."""
    beskrivelse = _exec_vaelg_flade({"opgave": "catalog", "fladetype": "scene"})["text"]
    assert "text x,y,label" in beskrivelse

    ok_out = _exec_vaelg_flade(
        {
            "opgave": "adjust",
            "antal": 1,
            "indhold": {
                "title": "Etiket",
                "fields": [{"kind": "slider", "bind": "x", "label": "X", "min": 0, "max": 100, "value": 50}],
                "elements": [{"kind": "text", "x": "{x}", "y": 50, "label": "Værdi: {x}"}],
            },
        }
    )
    assert "blok" in ok_out, ok_out
    niveau, fejl = _diagnosticér(_extract_json_from_blok(ok_out["blok"]))
    assert niveau == "ok", fejl

    # Negativ: kun `text` (uden `label`) afvises af guarden som død blok.
    fejl_out = _exec_vaelg_flade(
        {
            "opgave": "adjust",
            "antal": 1,
            "indhold": {
                "title": "Forkert felt",
                "fields": [{"kind": "slider", "bind": "x", "label": "X", "min": 0, "max": 100, "value": 50}],
                "elements": [{"kind": "text", "x": 10, "y": 50, "text": "glemt label"}],
            },
        }
    )
    assert "blok" not in fejl_out
    assert fejl_out.get("blok_fejl")


# --- ukendt input er UAFKLARET, ikke en falsk prosa-anbefaling (25/12-2026) -----------------------------------------

def test_fritekst_opgave_med_fladetype_hint_laeses_ud_fra_eksisterende_metadata():
    """Målt med en rigtig model: fuld dansk beskrivelse + fladetype=stats + antal=4 gav «prosa». Nu læses hintet via flade→læseopgave-tabellen."""
    out = _exec_vaelg_flade({"opgave": "Fire regioner skal aflæses som nøgletal", "fladetype": "stats", "antal": 4,
                             "indhold": {"items": [{"label": "Nord", "value": "120"}, {"label": "Syd", "value": "90"},
                                                   {"label": "Øst", "value": "150"}, {"label": "Vest", "value": "60"}]}})
    assert out["valg"] == "stats" and out["flade"] == "stats" and out["opgave_laest_som"] == "scan_numbers"
    assert "din fladetype «stats» er læst som scan_numbers" in out["text"] and out.get("blok")


@pytest.mark.parametrize("ord_, forventet_flade", [("sammenligning", "comparison"), ("nøgletal", "stats"), ("tidslinje", "timeline"),
                                                    ("valgmuligheder", "choices"), ("stats", "stats"), ("comparison", "comparison"), ("keyvalue", "keyvalue")])
def test_flade_typenavne_og_danske_navne_er_aliaser_for_deres_laeseopgave(ord_, forventet_flade):
    out = _exec_vaelg_flade({"opgave": ord_, "antal": 4, "delte_akser": 2})
    assert out["flade"] == forventet_flade and out["opgave_laest_som"], out


def test_ukendt_opgave_uden_hint_er_uafklaret_med_ordforraad_og_uden_prosa_anbefaling():
    out = _exec_vaelg_flade({"opgave": "Fire tal skal aflæses", "antal": 4})
    assert out["status"] == "ok" and out["valg"] == "uafklaret" and out["flade"] is None and out["vaerktoej"] is None
    t = out["text"]
    assert "Uafklaret" in t and "IKKE en anbefaling om prosa" in t and "scan_numbers" in t and "compare" in t
    assert "antal=4" in t and "Tærsklerne er rådgivende" in t and "vælg selv" in t.lower()
    assert "læseopgaven udløser ingen flade" not in t and "skriv prosa; en flade ville være dekoration" not in t


def test_none_er_stadig_et_aegte_prosa_valg_og_taerskler_er_uaendret_raadgivende():
    assert _exec_vaelg_flade({"opgave": "none"})["valg"] == "prosa"
    lav = _exec_vaelg_flade({"opgave": "scan_numbers", "antal": 1})
    assert lav["valg"] == "prosa" and "tre til otte" in lav["text"]            # tærsklen er uændret og forklarer sig
    assert _exec_vaelg_flade({"opgave": "compare", "antal": 4, "delte_akser": 2})["valg"] == "comparison"
    assert "opgave_laest_som" not in _exec_vaelg_flade({"opgave": "compare", "antal": 4, "delte_akser": 2})   # kendt ord: ingen omlaesning


def test_uafklaret_tælles_i_adoption_uden_at_tælle_som_flade(monkeypatch):
    set_ = []
    import core.services.flade_adoption as ad
    monkeypatch.setattr(ad, "_skriv", lambda post: set_.append(post))
    _exec_vaelg_flade({"opgave": "noget uforståeligt"})
    assert set_ == [{"haendelse": "valg", "kvalificerer": False, "bygget": False, "uafklaret": True}]


def test_catalog_er_uberoert_af_opgaveordforraadet():
    out = _exec_vaelg_flade({"opgave": "catalog"})
    assert out.get("valg") != "uafklaret"


def test_danske_navne_paa_udvidede_flader_er_ikke_aliaser_video_er_ikke_youtube():
    for ord_ in ("video", "fakta", "tabel"):
        assert _exec_vaelg_flade({"opgave": ord_, "antal": 3})["valg"] == "uafklaret", ord_
