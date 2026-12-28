import json
import sqlite3
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes.companion import router
from core.runtime import db_core, settings
from core.runtime.jarvisx_auth import issue_token
from core.services import visual_memory as vm

URL = "/companion/senses/summary"


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    path = tmp_path / "runtime.json"
    monkeypatch.setattr(settings, "SETTINGS_FILE", path)
    path.write_text(json.dumps({"household_senses_summary_enabled": True}))
    return path


@pytest.mark.parametrize("flag", [None, False, "true", 1])
def test_disabled_without_explicit_opt_in(monkeypatch, config, flag):
    config.write_text(json.dumps({"household_senses_summary_enabled": flag} if flag is not None else {}))
    read = Mock(return_value=[])
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", read)
    assert _get("owner").status_code == 404
    read.assert_not_called()


def _get(role):
    app = FastAPI()
    app.include_router(router)
    headers = {}
    if role:
        token = issue_token(user_id="tester", role=role)["token"]
        headers["Authorization"] = f"Bearer {token}"
    return TestClient(app).get(URL, headers=headers)


@pytest.mark.parametrize("role,status", [(None, 401), ("guest", 403), ("member", 403), ("external_peer", 403)])
def test_stop_before_read(monkeypatch, role, status):
    read = Mock(return_value=[])
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", read)
    assert _get(role).status_code == status
    read.assert_not_called()


@pytest.mark.parametrize("role", ["owner", "partner"])
def test_filtered_read_only(monkeypatch, role):
    latest = datetime.now(UTC) - timedelta(minutes=3)
    records = [{"captured_at": (latest - timedelta(days=i)).isoformat(),
                "camera": "PRIVATE", "description": "PRIVATE"} for i in [31, 0, 3]]
    before = repr(records)
    write = Mock(side_effect=RuntimeError("unexpected write"))
    monkeypatch.setattr(vm, "set_runtime_state_value", write)
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", lambda *a, **k: records)
    response = _get(role)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json() == {"count": 2, "latest_minute": latest.replace(second=0, microsecond=0).isoformat()}
    write.assert_not_called()
    assert repr(records) == before


def test_empty(monkeypatch):
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", lambda *a, **k: [])
    assert _get("partner").json() == {"count": 0, "latest_minute": None}


@pytest.mark.parametrize("value", [None, [{}], ["PRIVATE"], [{"captured_at": "PRIVATE"}],
                                   [{"captured_at": "9999-12-01T10:11:12Z"}]])
def test_bad_archive(monkeypatch, value):
    monkeypatch.setattr(db_core, "get_runtime_state_value_strict", lambda *a, **k: value)
    result = _get("owner")
    assert result.status_code == 503
    assert "PRIVATE" not in result.text


def test_summary_from_read_only_database(monkeypatch, tmp_path):
    app = FastAPI()
    app.include_router(router)
    token = issue_token(user_id="tester", role="partner")["token"]
    path = tmp_path / "synthetic.db"
    latest = datetime.now(UTC) - timedelta(minutes=2)
    records = [
        {"captured_at": latest.isoformat(), "description": "PRIVATE"},
        {"captured_at": (latest - timedelta(days=34)).isoformat(), "camera": "PRIVATE"},
    ]
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE runtime_state_kv(key TEXT PRIMARY KEY, value_json TEXT)")
    db.execute("INSERT INTO runtime_state_kv VALUES (?,?)", ("visual_memory.records", json.dumps(records)))
    db.commit()
    db.close()
    before = path.read_bytes()
    reader = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, check_same_thread=False)
    reader.row_factory = sqlite3.Row
    statements = []
    reader.set_trace_callback(statements.append)
    monkeypatch.setattr(db_core, "_RS_CACHE", {})
    monkeypatch.setattr(db_core, "connect", lambda: reader)
    try:
        response = TestClient(app).get(URL, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json() == {"count": 1, "latest_minute": latest.replace(second=0, microsecond=0).isoformat()}
        assert all(sql.startswith("SELECT ") for sql in statements)
        assert sum("visual_memory.records" in sql for sql in statements) == 1
        assert before == path.read_bytes()
    finally:
        reader.close()
