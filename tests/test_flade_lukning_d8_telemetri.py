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


def test_78_frigiv_certified_ydre_fejl_taelles_praecis_een_gang(logs, monkeypatch):
    from core.services import run_autonomy_context

    def kast():
        raise RuntimeError("autonomy-context utilgængelig")

    monkeypatch.setattr(run_autonomy_context, "current_run_id", kast)
    g = _gate_fc(run_id="")
    ud = g.feed(GYLDIG) + g.flush()
    assert "```jarvis-ui" not in ud
    assert len(_poster(logs)) == 1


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


def test_76_http_operatorrute_kraever_owner_og_matcher_cli_projektion(logs, capsys, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import central_auth, central_flade
    from core.identity import workspace_context
    from scripts.flade_projektion import main

    g = _gate_fc()
    g.feed(HTML)
    g.flush()
    flade_adoption.noter_svar(GYLDIG, run_id=RUN)

    monkeypatch.setattr(central_auth, "_unbound_owner_allowed", lambda: False)
    app = FastAPI()
    app.include_router(central_flade.router)
    client = TestClient(app)

    # Uautentificeret / unbound afvises fail-closed (403)
    ctx_unbound = workspace_context.set_context(workspace_name="w", user_id="", role="")
    try:
        assert client.get("/central/flade-projektion?dage=1").status_code == 403
    finally:
        workspace_context.reset_context(ctx_unbound)

    # Member afvises (403)
    ctx_member = workspace_context.set_context(workspace_name="w", user_id="u-member", role="member")
    try:
        assert client.get("/central/flade-projektion?dage=1").status_code == 403
    finally:
        workspace_context.reset_context(ctx_member)

    # Verificeret owner får samme projektion som headless CLI — uden følsomt indhold
    ctx_owner = workspace_context.set_context(workspace_name="w", user_id="u-owner", role="owner")
    try:
        r = client.get("/central/flade-projektion?dage=1")
        assert r.status_code == 200
        assert client.get("/central/flade-projektion?dage=0").status_code == 422
        assert client.get("/central/flade-projektion?dage=91").status_code == 422
    finally:
        workspace_context.reset_context(ctx_owner)

    assert main(["1"]) == 0
    cli_payload = json.loads(capsys.readouterr().out)
    assert r.json() == cli_payload
    assert r.json()["taelling"]["i_alt"] == 1
    assert r.json()["ack_observation"]["status"] == "not_projected"
    for hemmeligt in (RUN, "SECRET_BODY", "Vejr", "6,0"):
        assert hemmeligt not in r.text
