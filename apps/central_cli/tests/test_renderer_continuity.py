"""Continuity-v1: Centralen (jc) renderer til kontinuitetsfladen. Umålt vises som «umålt», aldrig som nul."""
from __future__ import annotations

from rich.console import Console

from central_cli.renderer import render_continuity, render_for, render_generic


def _text(panel) -> str:
    con = Console(record=True, width=120)
    con.print(panel)
    return con.export_text()


OK = {
    "status": "ok", "revision": 4, "age_s": 30,
    "sources": [{"source": "watched_link", "last_good": "2026-12-28T12:07:00Z", "age_s": 180, "enabled": True},
                {"source": "tests", "last_good": "2026-12-28T12:08:00Z", "age_s": 7200, "enabled": False}],
    "coverage": {"gaps": 2, "open": 1}, "obligations": [{"ref": "t7", "execution": "completed", "review": "pending"}],
    "omitted": {"optional_groups": 3}, "pending_delivery": {"measured": False},
    "sections": {"handoff": {"on": False, "reason": "flag_off"}},
    "local_response": {"available": False, "reason": "flag_off"}, "time": {"n": 0, "measured": False},
}


def test_en_ok_flade_viser_kilder_alder_huller_og_hvad_der_er_umaalt():
    out = _text(render_continuity(OK))
    assert "watched_link" in out and "3 min" in out and "2.0 t" in out
    assert "NEJ" in out  # den slukkede kilde er synlig
    assert "huller: 2 (åbne 1)" in out and "løfter: 1" in out and "udeladte grupper: 3" in out
    assert "levering: umålt" in out and "tid: umålt" in out
    assert "job: umålt" in out  # uden hjerteslag står jobbet som umålt, ikke som «ok»
    assert "handoff-blok: fra (flag_off)" in out and "lokalt svar: nej (flag_off)" in out


def test_en_kilde_uden_god_opdatering_staar_som_det_og_ikke_som_en_alder():
    data = {**OK, "sources": [{"source": "tests", "last_good": None, "age_s": None, "enabled": False}]}
    out = _text(render_continuity(data))
    assert "tests" in out and "ingen god opdatering" in out and "NEJ" in out and "umålt" not in out.split("alder")[1].split("huller")[0]


def test_episoder_vises_med_aaben_markeret_og_lukkede_med_interval():
    data = {**OK, "episodes": {"open": 1, "closed": 2, "recent": [
        {"subject": "discord", "opened_at": "2026-12-29T15:24:21Z", "closed_at": None},
        {"subject": "heartbeat", "opened_at": "2026-12-29T15:20:00Z", "closed_at": "2026-12-29T15:24:21Z"}]}}
    out = _text(render_continuity(data))
    assert "episoder: 1 åbne, 2 lukkede" in out
    assert "discord: ÅBEN siden 2026-12-29T15:24:21Z" in out
    assert "heartbeat: 2026-12-29T15:20:00Z → 2026-12-29T15:24:21Z" in out


def test_uden_episoder_staar_der_nul_og_ingen_liste():
    out = _text(render_continuity({**OK, "episodes": {"open": 0, "closed": 0, "recent": []}}))
    assert "episoder: 0 åbne, 0 lukkede" in out and "ÅBEN" not in out


def test_maalt_levering_vises_med_tal_og_nedsat_drift_staar_tydeligt():
    data = {**OK, "pending_delivery": {"pending": 3, "lost": 2, "degraded": True}}
    assert "ventende 3, tabt 2, NEDSAT" in _text(render_continuity(data))


def test_et_levende_job_viser_status_og_alder_og_et_dødt_job_staar_stille():
    beat = {"last_tick_at": "x", "age_s": 12, "interval_s": 30, "stale": False, "status": "ok", "added": 2,
            "error": None, "ticks": 5, "pending": 0, "lost": 0, "degraded": False, "last_bus_id": 9}
    alive = _text(render_continuity({**OK, "runtime": beat, "pending_delivery": {"pending": 0, "lost": 0,
                                                                                "degraded": False, "stale": False}}))
    assert "job: ok, sidste tick for 12 s siden, 5 tick siden start" in alive
    assert "STÅR STILLE" not in alive and "FORÆLDET" not in alive
    dead = _text(render_continuity({**OK, "runtime": {**beat, "stale": True, "age_s": 900, "status": "error",
                                                      "error": "OSError"},
                                    "pending_delivery": {"pending": 3, "lost": 0, "degraded": False, "stale": True}}))
    assert "STÅR STILLE" in dead and "FEJL OSError" in dead and "FORÆLDET" in dead and "15 min" in dead


def test_en_flade_der_ikke_er_ok_viser_status_og_aarsag_ikke_tomme_tal():
    out = _text(render_continuity({"status": "not_started", "reason": "no_store"}))
    assert "status: not_started (no_store)" in out and "revision" not in out


def test_render_for_vaelger_renderer_efter_kommando():
    assert "◈ KONTINUITET" in _text(render_for("continuity-v1", OK))
    assert _text(render_for("docs-drift", OK)) == _text(render_generic(OK))  # andre kommandoer er uændrede
