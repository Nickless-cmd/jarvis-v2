"""`vaelg_flade` som værktøj: svaret skal være handlingsbart og aldrig vælte turen."""

from core.tools.surface_tools import SURFACE_TOOL_DEFINITIONS, _exec_vaelg_flade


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
    """En gal payload må give prosa, ikke en undtagelse."""
    out = _exec_vaelg_flade({"opgave": None, "antal": "ikke-et-tal", "delte_akser": -5})
    assert out["status"] == "ok"
    assert out["valg"] == "prosa"


def test_executor_handles_missing_args_entirely():
    out = _exec_vaelg_flade({})
    assert out["status"] == "ok"
    assert out["valg"] == "prosa"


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
