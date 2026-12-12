"""Readback-aksen: blev filen læst tilbage på SAMME sti, i SAMME kørsel?"""
from __future__ import annotations

from core.services.verification_gate_telemetry import _readback_rate


def _ev(tool: str, run_id: str, path: str | None = None, ts: str = "2026-12-12T10:00:00+00:00"):
    p: dict = {"tool": tool, "run_id": run_id, "status": "ok"}
    if path is not None:
        p["path"] = path
    return (ts, p)


def test_samme_sti_taeller():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["with_path"] == 1
    assert r["read_back"] == 1
    assert r["rate"] == 1.0


def test_anden_sti_taeller_ikke():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-a", "/x/b.py", "2026-12-12T10:00:05+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back"] == 0
    assert r["rate"] == 0.0


def test_anden_koersel_taeller_ikke():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-b", "/x/a.py", "2026-12-12T10:00:05+00:00"),
    ]
    assert _readback_rate(evs)["read_back"] == 0


def test_laesning_foer_mutationen_taeller_ikke():
    evs = [
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
    ]
    assert _readback_rate(evs)["read_back"] == 0


def test_relativ_og_absolut_sti_matches():
    evs = [
        _ev("edit_file", "autonomous-a", "/repo/core/x.py", "2026-12-12T10:00:00+00:00"),
        _ev("verify_file_contains", "autonomous-a", "core/x.py", "2026-12-12T10:00:09+00:00"),
    ]
    assert _readback_rate(evs)["read_back"] == 1


def test_strata_holdes_adsilt():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
        _ev("write_file", "autonomous-b", "/x/b.py", "2026-12-12T10:01:00+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["by_stratum"]["visible"] == {"with_path": 1, "read_back": 1}
    assert r["by_stratum"]["autonomous"] == {"with_path": 1, "read_back": 0}


def test_ingen_maalbare_giver_none_ikke_nul():
    assert _readback_rate([])["rate"] is None
    r = _readback_rate([_ev("write_file", "visible-a", None)])
    assert r["mutations"] == 1
    assert r["with_path"] == 0
    assert r["rate"] is None
