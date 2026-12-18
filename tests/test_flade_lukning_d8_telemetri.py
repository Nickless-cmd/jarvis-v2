"""Lukning d8: 76 (operatørprojektion via produktionsvejen), 78 (tidlige gates tælles), 80 (ingen følsom telemetri)."""
from __future__ import annotations

import json

import pytest

from core.services import flade_adoption, flade_server_taeller as taeller

GYLDIG = (
    '```jarvis-ui\n{"type":"stats","title":"Vejr","items":'
    '[{"label":"Nu","value":"6,0 °C"}]}\n```'
)
HTML = '```jarvis-ui\n' + json.dumps({'type': 'html', 'html': '<p>SECRET_BODY</p>'}) + '\n```'
RUN = "run-SENSITIVE-4711"


@pytest.fixture
def logs(tmp_path, monkeypatch):
    monkeypatch.setattr(taeller, "_LOG_PATH", tmp_path / "server.jsonl")
    monkeypatch.setattr(taeller, "_dag_cache", None)
    monkeypatch.setattr(flade_adoption, "_LOG_PATH", tmp_path / "adoption.jsonl")
    return tmp_path


def _poster(logs):
    sti = logs / "server.jsonl"
    return [json.loads(x) for x in sti.read_text().splitlines()] if sti.exists() else []


def _gate_fc(run_id=RUN):
    from core.services.flade_stream_gate import FladeReleaseGate
    return FladeReleaseGate(run_id=run_id, fail_closed=True)


def test_78_html_authority_afvisning_taelles_gennem_gate(logs):
    g = _gate_fc()
    ud = g.feed(HTML) + g.flush()
    assert "```jarvis-ui" not in ud
    assert [p["udfald"] for p in _poster(logs)] == ["degraderet"]


def test_78_surface_fail_closed_pakkefejl_taelles(logs, monkeypatch):
    from core.services import widget_dokument
    orig, kald = widget_dokument.pak, [0]

    def pak(*a, **k):
        kald[0] += 1
        if kald[0] == 3:
            raise RuntimeError("PRIVATE_PACKING_SENTINEL")
        return orig(*a, **k)

    monkeypatch.setattr(widget_dokument, "pak", pak)
    g = _gate_fc()
    ud = g.feed(HTML) + g.flush()
    assert "```jarvis-ui" not in ud
    assert len(_poster(logs)) >= 1
    assert "PRIVATE_PACKING_SENTINEL" not in (logs / "server.jsonl").read_text()


def test_78_fail_closed_afvisning_uden_guardtaelling_taelles_praecis_een_gang(logs, monkeypatch):
    from core.services import jarvis_ui_guard

    def kast(*a, **k):
        raise RuntimeError("indre guard nede")

    monkeypatch.setattr(jarvis_ui_guard, "_normalisér_indre", kast)
    g = _gate_fc()
    ud = g.feed(GYLDIG) + g.flush()
    assert "```jarvis-ui" not in ud
    assert len(_poster(logs)) == 1  # før rettelsen: 0 (usynlig afvisning)


def test_78_gyldig_blok_taelles_ikke(logs):
    g = _gate_fc()
    assert "```jarvis-ui" in g.feed(GYLDIG) + g.flush()
    assert _poster(logs) == []


def test_76_80_operatorprojektion_laeser_produktionsskrevet_log_uden_foelsomt_indhold(logs, capsys):
    g = _gate_fc()
    g.feed(HTML)
    g.flush()
    flade_adoption.noter_svar(GYLDIG, run_id=RUN)
    from scripts.flade_projektion import main

    assert main(["1"]) == 0
    ud = capsys.readouterr().out
    p = json.loads(ud)
    assert p["taelling"]["i_alt"] == 1
    assert p["ack_observation"]["status"] == "not_projected"
    for kilde in (ud, (logs / "server.jsonl").read_text(),
                  (logs / "adoption.jsonl").read_text() if (logs / "adoption.jsonl").exists() else ""):
        for hemmeligt in (RUN, "SECRET_BODY", "PRIVATE_PACKING_SENTINEL", "Vejr", "6,0"):
            assert hemmeligt not in kilde
