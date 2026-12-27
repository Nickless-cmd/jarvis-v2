"""Tests for goal_reporter — de tre målinger føres tilbage til målet.

Kernen i testen er den beslutning der er let at tage fejl af: at det svageste
led bestemmer progress, ikke gennemsnittet.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from core.services import goal_reporter as gr


def test_criterion_fulfilment_caps_at_one_and_handles_none():
    assert gr._criterion_fulfilment(75, 75) == 1.0
    assert gr._criterion_fulfilment(150, 75) == 1.0  # i mål er i mål
    assert gr._criterion_fulfilment(37.5, 75) == 0.5
    assert gr._criterion_fulfilment(None, 75) is None
    assert gr._criterion_fulfilment("skrald", 75) is None


def test_progress_is_governed_by_the_weakest_criterion():
    # tick i mål (93 ≥ 75), dækning langt fra (36% < 80%) → 36/80 = 45%
    p = gr.compute_progress(tick_score=93.2, coverage_rate=0.36)
    assert p["progress_pct"] == 45
    assert p["weakest"] == "dækning"


def test_progress_is_100_only_when_both_criteria_are_met():
    p = gr.compute_progress(tick_score=93.2, coverage_rate=0.85, adherence=90.0)
    assert p["progress_pct"] == 100


def test_progress_is_none_without_measurements():
    p = gr.compute_progress(tick_score=None, coverage_rate=None)
    assert p["progress_pct"] is None
    assert p["weakest"] is None


def test_missing_coverage_gives_no_score():
    p = gr.compute_progress(tick_score=90.0, coverage_rate=None)
    assert p["progress_pct"] is None  # tick alene må ikke bære målet


def test_kriterier_viser_ugentlig_horisont_og_hvert_sit_resultat():
    p = gr.compute_progress(tick_score=78.9, coverage_rate=0.161)
    note = gr._format_note({"window_days": 7}, p)
    assert all(part["window_days"] == 7 for part in p["parts"])
    assert "rullende vindue 7 d" in note
    assert "tick-kvalitet: 78.9/100 (mål ≥75/100) ✓" in note
    assert "dækning: 16.1% (mål ≥80%) ✗" in note
    assert p["progress_pct"] == 20


def test_alternativ_horisont_kaldes_ikke_ugentlig():
    p = gr.compute_progress(tick_score=70.7, coverage_rate=0.012, window_days=30)
    note = gr._format_note({"window_days": 30}, p)
    assert all(part["window_days"] == 30 for part in p["parts"])
    assert "vindue 30 d; standard 7 d" in note
    assert "Ugentlig måling" not in note


def test_report_writes_update_to_the_goal(monkeypatch):
    written: dict = {}
    monkeypatch.setattr(
        gr,
        "collect_metrics",
        lambda *, days=7: {
            "tick_score": 90.0,
            "coverage_rate": 0.5,
            "adherence": 3.8,
            "window_days": days,
        },
    )
    monkeypatch.setattr(
        gr, "_find_goal", lambda *, title_fragment: {"goal_id": "goal_x", "progress_pct": 0}
    )

    import core.runtime.db_goals as dbg

    def fake_append(**kw):
        written.update(kw)
        return {"progress_pct": 62}

    monkeypatch.setattr(dbg, "append_goal_update", fake_append)

    res = gr.report_goal_metrics()

    assert res["status"] == "ok"
    assert written["goal_id"] == "goal_x"
    assert written["source"] == "goal_reporter"
    # adherence 3,8 % er nu det svageste led: 3,8/80 → 5
    assert written["progress_delta"] == 5
    assert res["to_progress"] == 5
    assert "adherence: 3.8%" in res["note"]
    assert "følger ikke målets kriterier" not in res["note"]


def test_dry_run_does_not_write(monkeypatch):
    monkeypatch.setattr(
        gr,
        "collect_metrics",
        lambda *, days=7: {"tick_score": 90.0, "coverage_rate": 0.5, "adherence": None,
                           "window_days": days},
    )
    monkeypatch.setattr(
        gr, "_find_goal", lambda *, title_fragment: {"goal_id": "goal_x", "progress_pct": 10}
    )

    import core.runtime.db_goals as dbg

    def explode(**kw):  # pragma: no cover — må ikke kaldes
        raise AssertionError("dry_run skrev til målet")

    monkeypatch.setattr(dbg, "append_goal_update", explode)

    res = gr.report_goal_metrics(dry_run=True)
    assert res["dry_run"] is True
    assert res["to_progress"] == 62


def test_missing_goal_is_reported_not_silent(monkeypatch):
    monkeypatch.setattr(
        gr,
        "collect_metrics",
        lambda *, days=7: {"tick_score": 90.0, "coverage_rate": 0.5, "adherence": None,
                           "window_days": days},
    )
    monkeypatch.setattr(gr, "_find_goal", lambda *, title_fragment: None)

    res = gr.report_goal_metrics()
    assert res["status"] == "error"
    assert "matcher" in res["error"]


@pytest.mark.parametrize(
    "verified_after_minutes, expected_reaction",
    [
        (None, 0.0),  # kun en hurtig læsning — intet verify-kald i events
        (30, 1.0),  # et strict verify-kald 30 min senere
    ],
)
def test_goal_is_judged_on_coverage_not_reaction_time(
    isolated_runtime, monkeypatch, verified_after_minutes, expected_reaction
):
    """Hele ledningen: ægte telemetri, ægte events-tabel, ægte mål-lager.

    Advarslen bærer `targets`, men bliver aldrig heedet gennem
    `record_verify_event` — så den mål-bundne dækning er 0,0 i BEGGE tilfælde,
    og målet kan ikke fullføres. Forskellen mellem de to tilfælde ligger nu
    udelukkende i `reaction_rate`: tids-aksen ser verify-kaldet efter 30 min
    (1,0), mens den ikke ser den hurtige læsning (0,0). Det er præcis pointen —
    reaktionstid er ikke dækning, og kun det ene af tallene må veje i scoren.
    """
    from core.runtime import db_goals
    from core.runtime.db import connect
    from core.services import agent_self_evaluation as ase
    from core.services import verification_gate_telemetry as vgt

    state: dict = {}
    monkeypatch.setattr(vgt, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(vgt, "save_json", lambda key, value: state.__setitem__(key, value))
    monkeypatch.setattr(ase, "tick_quality_summary", lambda *, days=7: {"avg_score": 95.0})
    monkeypatch.setattr(ase, "decision_adherence_summary", lambda: {"score": None})

    warned_at = datetime.now(UTC) - timedelta(hours=2)
    # Producenten sætter altid `targets` (verification_gate_telemetry:143). Uden
    # dem er advarslen ikke målbar, og heed-raten bliver None frem for 0/1.
    state[vgt._TELEMETRY_KEY] = {
        "surfaces": [
            {
                "at": warned_at.isoformat(),
                "kind": "unverified",
                "targets": ["core/services/goal_reporter.py"],
                "run_id": "visible-producer",
            }
        ],
        "reactions": [],
    }
    if verified_after_minutes is None:
        vgt.record_verify_event(
            tool="read_file",
            status="ok",
            at=warned_at + timedelta(seconds=10),
            verify_kind="light",
        )
    # events-tabellen oprettes af den isolerede runtime
    with connect() as conn:
        if verified_after_minutes is not None:
            conn.execute(
                "INSERT INTO events (kind, payload_json, created_at) VALUES (?, ?, ?)",
                (
                    "tool.completed",
                    json.dumps(
                        {
                            "tool": "verify_file_contains",
                            "status": "ok",
                            "path": "core/services/goal_reporter.py",
                        }
                    ),
                    (warned_at + timedelta(minutes=verified_after_minutes)).isoformat(),
                ),
            )

    goal = db_goals.create_goal(title="Bevis pålidelighed")

    res = gr.report_goal_metrics()

    assert res["status"] == "ok"
    assert res["metrics"]["coverage_error"] is None
    # Advarslen er ældre end heed-horisonten, så sweep'en lukker den som
    # «ignored»: measurable=1, heeded=0. Den mål-bundne dækning er derfor 0,0 —
    # også i tilfældet hvor tids-aksen ser et verify-kald.
    assert res["metrics"]["coverage_rate"] == 0.0
    assert res["metrics"]["coverage_measurable"] == 1
    # Tids-aksen lever videre som sit eget felt og skiller de to tilfælde.
    assert res["metrics"]["reaction_rate"] == expected_reaction
    assert res["to_progress"] == 0
    after = db_goals.get_goal(goal["goal_id"])
    assert after["progress_pct"] == 0
    assert after["status"] == "active"


def test_heed_paa_maal_aksen_giver_fuld_daekning(isolated_runtime, monkeypatch):
    """Modstykket: heed gennem `record_verify_event` med matchende target.

    Her rammer verify-kaldet faktisk det advarslen handlede om, inden for
    horisonten — og så ER dækningen 1,0 og målet kan fullføres. Uden denne gren
    ville testen ovenfor kun bevise at intet kan opnås.
    """
    from core.runtime import db_goals
    from core.services import agent_self_evaluation as ase
    from core.services import verification_gate_telemetry as vgt

    state: dict = {}
    monkeypatch.setattr(vgt, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(vgt, "save_json", lambda key, value: state.__setitem__(key, value))
    monkeypatch.setattr(ase, "tick_quality_summary", lambda *, days=7: {"avg_score": 95.0})
    monkeypatch.setattr(ase, "decision_adherence_summary", lambda: {"score": 90.0})

    warned_at = datetime.now(UTC) - timedelta(minutes=5)
    state[vgt._TELEMETRY_KEY] = {
        "surfaces": [
            {
                "at": warned_at.isoformat(),
                "kind": "unverified",
                "targets": ["core/services/goal_reporter.py"],
                "run_id": "visible-1",
            }
        ],
        "reactions": [],
    }
    vgt.record_verify_event(
        tool="verify_file_contains",
        status="ok",
        target="core/services/goal_reporter.py",
        verify_kind="strict",
        run_id="visible-2",
        at=warned_at + timedelta(seconds=20),
    )

    goal = db_goals.create_goal(title="Bevis pålidelighed")
    res = gr.report_goal_metrics()

    assert res["status"] == "ok"
    assert res["metrics"]["coverage_rate"] == 1.0
    assert res["metrics"]["coverage_measurable"] == 1
    assert res["to_progress"] == 100
    after = db_goals.get_goal(goal["goal_id"])
    assert after["status"] == "completed"


# --- Mål-aksen bærer dækningen (13/12-2026) --------------------------------
# Før dette målte `coverage_rate` udfaldsaksen, som kun matcher på TID (1:1).
# Målt 11/12-2026: 31 surfaces, 0 med `targets` → den mål-bundne heed_rate var
# None, mens tids-aksen gav 0,161 og dermed en score på 20. Tids-aksen er nu et
# sekundært reaktion-felt og må ikke hedde dækning.


def _patch_axes(monkeypatch, *, heed_rate, measurable, reaction):
    """Monkeypatch de tre akser collect_metrics læser (importeres ved kald)."""
    from core.services import verification_gate_telemetry as vgt

    monkeypatch.setattr(
        vgt,
        "get_telemetry_summary",
        lambda *, hours=24: {
            "heed_rate": heed_rate,
            "effective_heed_rate": heed_rate,
            "measurable_total": measurable,
            "heeded_total": 0 if heed_rate in (None, 0.0) else 1,
            "reaction_60s_rate": 0.5,
        },
    )
    monkeypatch.setattr(
        vgt, "measure_outcome_axis", lambda *, hours=24: dict(reaction)
    )
    monkeypatch.setattr(
        vgt,
        "measure_readback_axis",
        lambda *, hours=24: {
            "rate": None,
            "read_back": 0,
            "with_path": 0,
            "error": None,
        },
    )


def test_mal_akse_uden_maalbare_giver_ingen_score(monkeypatch):
    """0 målbare advarsler → coverage_rate None → progress_pct None.

    Tids-aksen siger 16,1 % (5/31). Det må ikke blive en dækning: den matcher
    ikke på mål, så den kan ikke sige om nogen advarsel blev fulgt.
    """
    _patch_axes(
        monkeypatch,
        heed_rate=None,
        measurable=0,
        reaction={"rate": 0.161, "verified": 5, "surfaces": 31, "error": None},
    )

    m = gr.collect_metrics()
    assert m["coverage_rate"] is None
    assert m["coverage_measurable"] == 0

    p = gr.compute_progress(tick_score=93.2, coverage_rate=m["coverage_rate"])
    assert p["progress_pct"] is None
    assert p["weakest"] != "dækning"

    note = gr._format_note(m, p)
    assert "dækning: ingen måling — 0 målbare advarsler i vinduet" in note
    assert "targets mangler" in note


def test_mal_akse_rate_bruges_som_daekning(monkeypatch):
    """measurable_total ≥ 1 → heed_rate er dækningen, og den vejer i scoren."""
    _patch_axes(
        monkeypatch,
        heed_rate=0.8,
        measurable=4,
        reaction={"rate": 0.161, "verified": 5, "surfaces": 31, "error": None},
    )

    m = gr.collect_metrics()
    assert m["coverage_rate"] == 0.8
    assert m["coverage_measurable"] == 4

    p = gr.compute_progress(
        tick_score=93.2, coverage_rate=m["coverage_rate"], adherence=90.0
    )
    assert p["progress_pct"] == 100  # 0,8/0,8 = 1,0 og tick er i mål

    # Tids-aksen står stadig i noten — som reaktion, ikke som dækning.
    note = gr._format_note(m, p)
    assert "reaktion (tids-matched 1:1): 16.1%" in note
    assert "dækning: 80%" in note


def test_tidsaksen_er_selvstaendigt_reaktionsfelt(monkeypatch):
    """Tids-aksen rapporteres videre, men under sit eget navn."""
    _patch_axes(
        monkeypatch,
        heed_rate=None,
        measurable=0,
        reaction={"rate": 0.161, "verified": 5, "surfaces": 31, "error": None},
    )

    m = gr.collect_metrics()
    assert m["reaction_rate"] == 0.161
    assert m["reaction_verified"] == 5
    assert m["reaction_surfaces"] == 31
    assert "heed_rate" not in m  # det gamle navn for tids-raten er væk


# ── Dækningen skal kunne antage en værdi ────────────────────────────────────
# Målt 13/12-2026: gatens heed-rate er 0/0 i hvert vindue (measurable_total=0),
# så `compute_progress` gav None og målet stod fast på 20 % i 36 timer, mens
# readback-aksen målte 21,8 %. Fallbacken vælger den akse der KAN måle, og
# bærer valget videre som `coverage_axis` så noten kan navngive det.


def _metrics_patches(monkeypatch, *, heed, measurable, readback):
    monkeypatch.setattr(
        "core.services.verification_gate_telemetry.get_telemetry_summary",
        lambda *, hours=24: {
            "heed_rate": heed,
            "measurable_total": measurable,
            "heeded_total": 0,
        },
    )
    monkeypatch.setattr(
        "core.services.verification_gate_telemetry.measure_outcome_axis",
        lambda *, hours=24: {"rate": None, "verified": 0, "surfaces": 0},
    )
    monkeypatch.setattr(
        "core.services.verification_gate_telemetry.measure_readback_axis",
        lambda *, hours=24: readback,
    )
    monkeypatch.setattr(
        "core.services.agent_self_evaluation.tick_quality_summary",
        lambda *, days=7: {"avg_score": 95.0},
    )
    monkeypatch.setattr(
        "core.services.agent_self_evaluation.decision_adherence_summary",
        lambda: {"score": None},
    )


def test_daekningen_falder_tilbage_paa_readback_naar_gaten_ikke_kan_maale(monkeypatch):
    _metrics_patches(
        monkeypatch,
        heed=None,
        measurable=0,
        readback={"rate": 0.5, "read_back": 50, "with_path": 100},
    )
    m = gr.collect_metrics(days=7)
    assert m["coverage_axis"] == "readback"
    assert m["coverage_rate"] == 0.5
    p = gr.compute_progress(tick_score=m["tick_score"], coverage_rate=m["coverage_rate"])
    assert p["progress_pct"] == 62  # 0,5/0,8 = 0,625 — hverken 0 eller None
    assert p["weakest"] == "dækning"


def test_heed_raten_vinder_naar_gaten_har_maal(monkeypatch):
    """Fallbacken må ikke overskrive en ægte heed-rate, selv når readback er højere."""
    _metrics_patches(
        monkeypatch,
        heed=0.25,
        measurable=4,
        readback={"rate": 0.9, "read_back": 90, "with_path": 100},
    )
    m = gr.collect_metrics(days=7)
    assert m["coverage_axis"] == "heed"
    assert m["coverage_rate"] == 0.25


def test_uden_baade_heed_og_readback_er_daekningen_none(monkeypatch):
    _metrics_patches(
        monkeypatch,
        heed=None,
        measurable=0,
        readback={"rate": None, "read_back": 0, "with_path": 0},
    )
    m = gr.collect_metrics(days=7)
    assert m["coverage_axis"] is None
    assert m["coverage_rate"] is None
    assert gr.compute_progress(tick_score=95.0, coverage_rate=None)["progress_pct"] is None


def test_noten_navngiver_readback_aksen_naar_gaten_ikke_kan_maale(monkeypatch):
    """Noten må ikke påstå en heed-rate der ikke findes.

    Målt 13/12-2026: noten skrev «0/0 målbare advarsler heedet» om et tal der
    kom fra readback-aksen — en påstand om en nævner der er tom.
    """
    _metrics_patches(
        monkeypatch,
        heed=None,
        measurable=0,
        readback={"rate": 0.5, "read_back": 50, "with_path": 100},
    )
    m = gr.collect_metrics(days=7)
    m["window_days"] = 7
    note = gr._format_note(
        m, gr.compute_progress(tick_score=m["tick_score"], coverage_rate=m["coverage_rate"])
    )
    assert "readback-aksen" in note
    assert "0/0" not in note


# ── Akse-skift: et spring hen over en ny nævner er ikke adfærd ──────────────
# Målt 13/12-2026 på det levende mål: 20 → 27 → 55 → 56 på 65 minutter. Alle
# fire tal var ægte målinger, men tre af springene kom fra at nævneren blev
# omdefineret (heed → readback). Uden en akse på rækken er den slags spring
# uskelnelig fra fremgang — også for mig selv en uge senere.


def _metrics(axis):
    return {
        "tick_score": 90.0,
        "coverage_rate": 0.5,
        "coverage_axis": axis,
        "adherence": None,
        "window_days": 7,
    }


def test_akse_skift_giver_intet_delta_men_absolut_tal(monkeypatch):
    monkeypatch.setattr(gr, "collect_metrics", lambda *, days=7: _metrics("readback_60m"))
    monkeypatch.setattr(
        gr, "_find_goal", lambda *, title_fragment: {"goal_id": "goal_x", "progress_pct": 20}
    )

    import core.runtime.db_goals as dbg

    monkeypatch.setattr(dbg, "_last_axis", lambda goal_id: "heed")
    written = {}

    def fake_append(**kw):
        written.update(kw)
        return {"progress_pct": kw.get("absolute_progress")}

    monkeypatch.setattr(dbg, "append_goal_update", fake_append)

    res = gr.report_goal_metrics()

    assert written["progress_delta"] is None, "et akse-skift må ikke bogføres som bevægelse"
    assert written["axis"] == "readback_60m"
    assert written["absolute_progress"] == res["to_progress"]
    assert res["axis_skift"] is True
    assert "AKSE SKIFTET: heed → readback_60m" in res["note"]


def test_samme_akse_giver_delta_som_foer(monkeypatch):
    monkeypatch.setattr(gr, "collect_metrics", lambda *, days=7: _metrics("heed"))
    monkeypatch.setattr(
        gr, "_find_goal", lambda *, title_fragment: {"goal_id": "goal_x", "progress_pct": 20}
    )

    import core.runtime.db_goals as dbg

    monkeypatch.setattr(dbg, "_last_axis", lambda goal_id: "heed")
    written = {}
    monkeypatch.setattr(
        dbg, "append_goal_update", lambda **kw: written.update(kw) or {"progress_pct": 62}
    )

    res = gr.report_goal_metrics()

    assert res["axis_skift"] is False
    assert written["progress_delta"] == res["to_progress"] - 20
    assert written["absolute_progress"] is None


def test_ukendt_forrige_akse_giver_delta(monkeypatch):
    """Ingen registreret akse = ingen påstand om skift. Rækker fra før 13/12."""
    monkeypatch.setattr(gr, "collect_metrics", lambda *, days=7: _metrics("readback_60m"))
    monkeypatch.setattr(
        gr, "_find_goal", lambda *, title_fragment: {"goal_id": "goal_x", "progress_pct": 20}
    )

    import core.runtime.db_goals as dbg

    monkeypatch.setattr(dbg, "_last_axis", lambda goal_id: None)
    written = {}
    monkeypatch.setattr(
        dbg, "append_goal_update", lambda **kw: written.update(kw) or {"progress_pct": 62}
    )

    res = gr.report_goal_metrics()

    assert res["axis_skift"] is False
    assert written["progress_delta"] == res["to_progress"] - 20


# --- adherence + selv-prediktion som led i scoren ---------------------------


def test_adherence_none_giver_aldrig_100():
    p = gr.compute_progress(tick_score=95.0, coverage_rate=0.95, adherence=None)
    assert p["progress_pct"] is not None and p["progress_pct"] < 100
    assert "adherence" in p["unmeasured"]


def test_umaalt_tick_giver_ikke_100():
    p = gr.compute_progress(tick_score=None, coverage_rate=0.95, adherence=90.0)
    assert p["progress_pct"] == 99
    assert "tick-kvalitet" in p["unmeasured"]


def test_manglende_daekning_med_adherence_regner_over_maalte_led():
    p = gr.compute_progress(tick_score=80.0, coverage_rate=None, adherence=83.0)
    assert p["progress_pct"] is not None
    adh = next(x for x in p["parts"] if x["name"] == "adherence")
    assert round(100 * adh["fulfilment"]) == 100
    assert p["progress_pct"] == 99  # missing coverage cannot complete the goal
    assert p["unmeasured"] == ["dækning", "tomme løfter"]
    note = gr._format_note({"window_days": 7}, p)
    assert "dækning: ingen måling" in note
    assert "ikke målt: dækning" in note


def test_umaalt_daekning_afslutter_ikke_maal(isolated_runtime, monkeypatch):
    from core.runtime import db_goals

    goal = db_goals.create_goal(title="Bevis pålidelighed")
    monkeypatch.setattr(gr, "collect_metrics", lambda *, days=7: {
        "tick_score": 95.0, "coverage_rate": None, "adherence": 90.0,
        "window_days": days,
    })
    result = gr.report_goal_metrics()
    assert result["to_progress"] == 99
    assert db_goals.get_goal(goal["goal_id"])["status"] == "active"


def test_dry_run_gemmer_ikke_prediktionsscoring(isolated_runtime, monkeypatch):
    from core.runtime import db_goals
    from core.services import self_model_predictive as predictive

    db_goals.create_goal(title="Bevis pålidelighed")
    monkeypatch.setattr(predictive, "_load_predictions", lambda: [{"v": 1}])
    writes = []
    monkeypatch.setattr(predictive, "_save_predictions", writes.append)
    result = gr.report_goal_metrics(dry_run=True)
    assert result["status"] == "ok"
    assert writes == []


def test_adherence_foelger_efter_den_tredje_hollow_akse():
    p = gr.compute_progress(
        tick_score=95.0, coverage_rate=0.9, hollow_rate=0.04, adherence=40.0
    )
    assert [x["name"] for x in p["parts"]] == [
        "tick-kvalitet",
        "dækning",
        "tomme løfter",
        "adherence",
        "selv-prediktion",
    ]
    assert p["progress_pct"] == 50
    assert p["weakest"] == "adherence"


def test_prediktion_taeller_ikke_ved_n_under_5():
    lav = gr.compute_progress(
        tick_score=95.0,
        coverage_rate=0.9,
        adherence=90.0,
        prediction_accuracy=0.0,
        prediction_n=4,
    )
    assert lav["progress_pct"] == 100
    pred = next(x for x in lav["parts"] if x["name"] == "selv-prediktion")
    assert pred["measured"] is None
    assert "selv-prediktion" not in lav["unmeasured"]
    hoj = gr.compute_progress(
        tick_score=95.0,
        coverage_rate=0.9,
        adherence=90.0,
        prediction_accuracy=0.2,
        prediction_n=5,
    )
    assert hoj["progress_pct"] == 50 and hoj["weakest"] == "selv-prediktion"


# --- tredje akse: tomme løfter (side-5793a8d040) ---------------------------


def test_hollow_axis_is_optional_and_leaves_existing_score_alone():
    p = gr.compute_progress(tick_score=93.2, coverage_rate=0.85, adherence=90.0)
    assert [x["name"] for x in p["parts"]] == [
        "tick-kvalitet",
        "dækning",
        "tomme løfter",
        "adherence",
        "selv-prediktion",
    ]
    assert p["progress_pct"] == 100


def test_hollow_axis_lower_is_better_and_can_be_weakest():
    p = gr.compute_progress(
        tick_score=93.2, coverage_rate=0.85, hollow_rate=0.11, adherence=90.0
    )
    assert p["weakest"] == "tomme løfter"
    assert p["progress_pct"] == round(100 * 5.0 / 11.0)
    ok = gr.compute_progress(
        tick_score=93.2, coverage_rate=0.85, hollow_rate=0.04, adherence=90.0
    )
    assert ok["progress_pct"] == 100


def test_hollow_axis_counts_only_forced_events(monkeypatch):
    import json
    import sqlite3
    from contextlib import contextmanager
    from datetime import UTC, datetime

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE events (kind TEXT, payload_json TEXT, created_at TEXT)")
    now = datetime.now(UTC).isoformat()

    def add(forced, resolved, tc):
        conn.execute(
            "INSERT INTO events VALUES (?,?,?)",
            ("runtime.hollow_promise_outcome",
             json.dumps({"forced": forced, "resolved": resolved, "tool_calls": tc}), now),
        )

    for _ in range(8):
        add(True, True, 1)
    add(True, False, 0)
    add(True, False, 0)
    for _ in range(5):
        add(False, False, 0)  # støj: må ikke tælle

    @contextmanager
    def fake_connect():
        yield conn

    from core.runtime import db as dbmod

    monkeypatch.setattr(dbmod, "connect", fake_connect)
    r = gr.measure_hollow_promise_axis(days=7)
    assert (r["empty"], r["forced"]) == (2, 10)
    assert r["rate"] == 0.2


def test_hollow_axis_db_failure_gives_none(monkeypatch):
    from core.runtime import db as dbmod

    def boom():
        raise RuntimeError("nede")

    monkeypatch.setattr(dbmod, "connect", boom)
    r = gr.measure_hollow_promise_axis()
    assert r["rate"] is None and r["error"] == "nede"


# ── måltekst ↔ scorer må ikke kunne divergere stille ─────────────────────────

def test_axis_change_forces_goal_text_review():
    """Skifter en akse/tærskel, fejler denne til målteksten er gennemgået.

    Gennemgå goal.description (db_goals.update_goal_fields), og opdatér derefter
    gr.REVIEWED_AXES_FINGERPRINT bevidst. Kravet «ingen løfter uden opfølgning»
    skal bevares i teksten, også selvom det ikke har en akse.
    """
    assert gr.scoring_axes_fingerprint() == gr.REVIEWED_AXES_FINGERPRINT


def test_scoring_axes_use_the_live_targets():
    targets = {n: t for n, _a, t in gr.SCORING_AXES}
    assert targets["tick-kvalitet"] == gr.TICK_TARGET
    assert targets["dækning"] == gr.COVERAGE_TARGET


def test_description_drift_flags_retired_heed_rate():
    old = "Tick-kvalitet skal op over 75. R2 heed-rate over 80%. Ingen lovniger uden opfølgning."
    assert gr.description_drift(old) == ["heed-rate"]
    assert gr.description_drift("Dækning over 80%. Ingen løfter uden opfølgning.") == []
    assert gr.description_drift(None) == []


def test_comment_does_not_cite_retired_metric_as_verbatim_requirement():
    import inspect
    src = inspect.getsource(gr)
    assert "ordret fra beskrivelsen" not in src


def test_hollow_none_staar_som_umaalt_uden_at_aendre_score():
    p = gr.compute_progress(tick_score=93.2, coverage_rate=0.85, adherence=90.0, hollow_rate=None)
    assert "tomme løfter" in p["unmeasured"]
    h = next(x for x in p["parts"] if x["name"] == "tomme løfter")
    assert h["measured"] is None and h["fulfilment"] is None
    assert p["progress_pct"] == 100


def test_hollow_maalt_rate_giver_uaendret_progress_og_parts():
    p = gr.compute_progress(tick_score=93.2, coverage_rate=0.85, adherence=90.0, hollow_rate=0.095)
    assert p["progress_pct"] == round(100 * (gr.HOLLOW_TARGET / 9.5))
    assert "tomme løfter" not in p["unmeasured"]
    assert p["weakest"] == "tomme løfter"
    h = next(x for x in p["parts"] if x["name"] == "tomme løfter")
    assert h == {
        "name": "tomme løfter", "measured": 9.5, "target": gr.HOLLOW_TARGET,
        "unit": "%", "lower_is_better": True, "window_days": gr.DEFAULT_WINDOW_DAYS,
        "fulfilment": gr.HOLLOW_TARGET / 9.5,
    }
    assert [x["name"] for x in p["parts"]] == [
        "tick-kvalitet", "dækning", "tomme løfter", "adherence", "selv-prediktion"]


# --- Dedup pr. (dag, mål) og run-adskillelse (23/12-2026) -------------------


def _dedup_state(monkeypatch, surfaces):
    from core.services import verification_gate_telemetry as vgt

    state = {vgt._TELEMETRY_KEY: {"surfaces": surfaces, "reactions": []}}
    monkeypatch.setattr(vgt, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(vgt, "save_json", lambda key, value: state.__setitem__(key, value))


def _surface(at, run_id, heeded_by=None, heeded_run_id=None, target="tests/golden/x.json"):
    s = {"at": at.isoformat(), "kind": "unverified", "targets": [target],
         "run_id": run_id, "resolved": True}
    if heeded_by:
        s["heeded_by"] = heeded_by
        s["heeded_kind"] = "light"
        s["heeded_run_id"] = heeded_run_id
    return s


def test_fem_gentagne_laesninger_af_samme_fil_giver_naevner_1(monkeypatch):
    base = datetime.now(UTC) - timedelta(hours=2)
    rows = [
        _surface(base + timedelta(minutes=i), f"visible-{i}",
                 "read_file", "visible-other")
        for i in range(5)
    ]
    _dedup_state(monkeypatch, rows)
    res = gr.measure_dedup_heed_axis(days=7)
    assert res["measurable"] == 1
    assert res["heeded"] == 1
    assert res["rate"] == 1.0


def test_samme_fil_paa_to_dage_giver_to_i_naevneren(monkeypatch):
    base = datetime.now(UTC) - timedelta(days=2)
    rows = [_surface(base, "visible-a"), _surface(base + timedelta(days=1), "visible-b")]
    _dedup_state(monkeypatch, rows)
    assert gr.measure_dedup_heed_axis(days=7)["measurable"] == 2


def test_heed_i_samme_run_taeller_ikke(monkeypatch):
    at = datetime.now(UTC) - timedelta(hours=1)
    _dedup_state(monkeypatch, [_surface(at, "visible-1", "read_file", "visible-1")])
    res = gr.measure_dedup_heed_axis(days=7)
    assert (res["measurable"], res["heeded"], res["same_run"]) == (1, 0, 1)
    assert res["rate"] == 0.0


def test_udelad_manglende_producent_men_bevar_uverificerbar_kvittering(monkeypatch):
    at = datetime.now(UTC) - timedelta(hours=1)
    _dedup_state(monkeypatch, [
        _surface(at, "", "read_file", "visible-2", target="a/one.py"),
        _surface(at, "visible-1", "read_file", None, target="a/two.py"),
    ])
    res = gr.measure_dedup_heed_axis(days=7)
    assert (res["measurable"], res["heeded"], res["unverifiable"]) == (1, 0, 1)
    assert res["rate"] == 0.0


def test_collect_metrics_rapporterer_raa_og_dedup_side_om_side(monkeypatch):
    base = datetime.now(UTC) - timedelta(hours=2)
    rows = [
        _surface(base + timedelta(minutes=i), f"visible-{i}", "read_file", "visible-z")
        for i in range(4)
    ] + [_surface(base, "visible-q", target="b/other.py")]
    _dedup_state(monkeypatch, rows)
    _metrics_patches(
        monkeypatch, heed=0.8, measurable=5,
        readback={"rate": None, "read_back": 0, "with_path": 0, "error": None},
    )
    m = gr.collect_metrics(days=7)
    assert m["coverage_rate_raw"] == 0.8
    assert m["coverage_dedup_measurable"] == 2
    assert m["coverage_dedup_heeded"] == 1
    assert m["coverage_rate"] == 0.5


def test_udeladte_flader_giver_ikke_kredit_via_raa_rate(monkeypatch):
    at = datetime.now(UTC) - timedelta(minutes=5)
    _dedup_state(monkeypatch, [_surface(at, "", "read_file", "visible-B")])
    _metrics_patches(monkeypatch, heed=1.0, measurable=1,
                     readback={"rate": None, "read_back": 0, "with_path": 0})
    m = gr.collect_metrics(days=7)
    assert m["coverage_rate_raw"] == 1.0
    assert m["coverage_excluded_surfaces"] == 1
    assert m["coverage_dedup_measurable"] == 0
    assert m["coverage_rate"] is None
