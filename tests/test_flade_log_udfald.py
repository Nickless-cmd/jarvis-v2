"""flade_log skal acceptere de udfald klienten faktisk sender (DIL lag 4)."""
import asyncio
import json

import pytest
from pydantic import ValidationError

from apps.api.jarvis_api.routes import flade_log as flade_log_route
from apps.api.jarvis_api.routes.flade_log import FladeSnapshot


@pytest.mark.parametrize("udfald", ["native", "native-delvis", "settle-afvigelse", "parse-null"])
def test_kendte_udfald_accepteres(udfald: str) -> None:
    assert FladeSnapshot(udfald=udfald).udfald == udfald


def test_ukendt_udfald_afvises() -> None:
    with pytest.raises(ValidationError):
        FladeSnapshot(udfald="noget-andet")


def test_run_id_persisteres_i_den_skrevne_loglinje(tmp_path, monkeypatch) -> None:
    log_path = tmp_path / "flade_log.jsonl"
    monkeypatch.setattr(flade_log_route, "_LOG_PATH", log_path)

    svar = asyncio.run(flade_log_route.flade_log(
        FladeSnapshot(udfald="native", run_id="visible-test-123")
    ))

    assert svar.status_code == 202
    linje = json.loads(log_path.read_text(encoding="utf-8"))
    assert linje["run_id"] == "visible-test-123"
