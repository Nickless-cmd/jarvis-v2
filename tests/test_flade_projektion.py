"""Telemetri-projektionen for flader (acceptscenarie 76 og 81).

Testene maaler FUNKTIONEN: `projektion()` læser kun taeller-loggen og samler
aggregatorer uden at skrive noget, og ack-observationen melder ``not_projected``
i stedet for at taelle manglende ack som en succes.
"""
from __future__ import annotations

import json

from core.services import flade_server_taeller as taeller


def test_76_projektion_er_readonly_og_samler_aggregatorer(tmp_path, monkeypatch):
    monkeypatch.setattr(taeller, "_LOG_PATH", tmp_path / "x.jsonl")
    from core.services.flade_projektion import projektion
    p = projektion(3)
    assert p["dage"] == 3
    assert {"taelling", "daekning", "adoption", "ack_observation"} <= set(p)
    assert p["taelling"]["i_alt"] == 0
    assert not (tmp_path / "x.jsonl").exists()


def test_76_cli_printer_json(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr(taeller, "_LOG_PATH", tmp_path / "x.jsonl")
    from scripts.flade_projektion import main
    assert main(["2"]) == 0
    assert json.loads(capsys.readouterr().out)["dage"] == 2
    assert main(["abc"]) == 2


def test_81_projektion_taeller_aldrig_manglende_ack_som_succes():
    from core.services.flade_projektion import projektion
    ack = projektion(1)["ack_observation"]
    assert ack["status"] == "not_projected" and ack["coverage"] == "none"
    assert "rendered" not in ack and "client_reports" not in ack
