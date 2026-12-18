"""Lukning c4: 78 (gate-fejl tælles), 76 (projektion), 81 (ingen falsk forbedring)."""
from __future__ import annotations

import json

from core.services import flade_server_taeller as taeller
from core.services.flade_stream_gate import _DEGRADERET


def _gate():
    from core.services.flade_stream_gate import FladeReleaseGate
    return FladeReleaseGate


def test_78_frigiv_gate_fejl_taelles(tmp_path, monkeypatch):
    sti = tmp_path / "log.jsonl"
    monkeypatch.setattr(taeller, "_LOG_PATH", sti)
    monkeypatch.setattr(taeller, "_dag_cache", None)
    from core.services import jarvis_ui_guard

    def _kast(*a, **k):
        raise RuntimeError("guard nede")

    monkeypatch.setattr(jarvis_ui_guard, "normalisér", _kast)
    gate = _gate().__new__(_gate())  # uden __init__
    gate._degraderet = 0
    gate._run_id = "r"
    ud = gate._frigiv("```jarvis-ui\n{}\n```")
    assert ud == _DEGRADERET
    poster = [json.loads(linje) for linje in sti.read_text().splitlines()]
    assert len(poster) == 1 and poster[0]["udfald"] == "degraderet"
    assert "guard nede" not in sti.read_text()  # ingen fejltekst (privacy)


# 76 og 81 (projektionen og ack-observationen) ligger i tests/test_flade_projektion.py
# — filen der baerer modulnavnet, som daeknings-hooken kraever.
