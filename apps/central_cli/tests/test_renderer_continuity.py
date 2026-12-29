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
    assert "handoff-blok: fra (flag_off)" in out and "lokalt svar: nej (flag_off)" in out


def test_en_kilde_uden_god_opdatering_staar_som_det_og_ikke_som_en_alder():
    data = {**OK, "sources": [{"source": "tests", "last_good": None, "age_s": None, "enabled": False}]}
    out = _text(render_continuity(data))
    assert "tests" in out and "ingen god opdatering" in out and "NEJ" in out and "umålt" not in out.split("alder")[1].split("huller")[0]


def test_maalt_levering_vises_med_tal_og_nedsat_drift_staar_tydeligt():
    data = {**OK, "pending_delivery": {"pending": 3, "lost": 2, "degraded": True}}
    assert "ventende 3, tabt 2, NEDSAT" in _text(render_continuity(data))


def test_en_flade_der_ikke_er_ok_viser_status_og_aarsag_ikke_tomme_tal():
    out = _text(render_continuity({"status": "not_started", "reason": "no_store"}))
    assert "status: not_started (no_store)" in out and "revision" not in out


def test_render_for_vaelger_renderer_efter_kommando():
    assert "◈ KONTINUITET" in _text(render_for("continuity-v1", OK))
    assert _text(render_for("docs-drift", OK)) == _text(render_generic(OK))  # andre kommandoer er uændrede
