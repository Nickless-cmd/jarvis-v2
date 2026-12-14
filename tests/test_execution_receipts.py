"""Receipts beviser kun runtime-proveniens — aldrig ekstern virkning.

Modulet siger det selv: et ``tool.completed`` beviser at runtime afsluttede et
bestemt kald, ikke at en side-effekt indtraf. Testene her vogter kontrakten:
opslaget returnerer praecis én raekke bundet til BAADE call_id og
operation_key, og en ugyldig scope giver TOM autoritet frem for opdigtede
tilladelser.

Databasen er en RIGTIG sqlite. En fake der returnerer samme raekker uanset
SQL kan ikke se den WHERE-gren der afgoer om run_id og kind faktisk indsnævrer.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from core.services.execution_receipts import (
    parse_scope,
    same_authority,
    validate_tool_completed_receipt,
)


@pytest.fixture()
def db():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE events ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "kind TEXT, payload_json TEXT, created_at TEXT)"
    )
    conn.commit()
    yield conn
    conn.close()


def _indsæt(conn, *, call_id, operation_key, run_id="r1", kind="tool.completed"):
    payload = json.dumps(
        {"call_id": call_id, "operation_key": operation_key, "run_id": run_id}
    )
    conn.execute(
        "INSERT INTO events (kind, payload_json, created_at) VALUES (?,?,?)",
        (kind, payload, "2026-12-08T00:00:00Z"),
    )
    conn.commit()


def test_finder_praecis_en_receipt_bundet_til_kald_og_operation(db):
    _indsæt(db, call_id="c1", operation_key="op-a")
    _indsæt(db, call_id="c1", operation_key="op-b")
    receipt = validate_tool_completed_receipt(lambda: db, "c1", "op-b")
    assert receipt["call_id"] == "c1"
    assert receipt["operation_key"] == "op-b"
    assert receipt["event_id"] > 0


def test_afviser_naar_operationen_ikke_er_bundet(db):
    _indsæt(db, call_id="c1", operation_key="op-a")
    with pytest.raises(ValueError, match="ikke bundet"):
        validate_tool_completed_receipt(lambda: db, "c1", "op-anden")


def test_afviser_tvetydig_receipt(db):
    """To receipts for samme kald OG operation er ikke et bevis — det er tvivl."""
    _indsæt(db, call_id="c1", operation_key="op-a")
    _indsæt(db, call_id="c1", operation_key="op-a")
    with pytest.raises(ValueError, match="tvetydig"):
        validate_tool_completed_receipt(lambda: db, "c1", "op-a")


def test_afviser_ukendt_kald(db):
    with pytest.raises(ValueError, match="ingen tool.completed"):
        validate_tool_completed_receipt(lambda: db, "ukendt", "op-a")


def test_kraever_call_id_og_operation(db):
    with pytest.raises(ValueError, match="call_id"):
        validate_tool_completed_receipt(lambda: db, "", "op-a")
    with pytest.raises(ValueError, match="operation_key"):
        validate_tool_completed_receipt(lambda: db, "c1", "")


def test_run_id_indsnaevrer_opslaget(db):
    _indsæt(db, call_id="c1", operation_key="op-a", run_id="r1")
    assert validate_tool_completed_receipt(lambda: db, "c1", "op-a", run_id="r1")
    with pytest.raises(ValueError, match="ingen tool.completed"):
        validate_tool_completed_receipt(lambda: db, "c1", "op-a", run_id="r2")


def test_andre_event_typer_taeller_ikke(db):
    """Et tool.started er ikke et tool.completed — kind-feltet skal virke."""
    _indsæt(db, call_id="c1", operation_key="op-a", kind="tool.started")
    with pytest.raises(ValueError, match="ingen tool.completed"):
        validate_tool_completed_receipt(lambda: db, "c1", "op-a")


def test_ugyldig_scope_giver_tom_autoritet():
    """Fail-closed: en oedelagt scope maa aldrig blive til opdigtede tilladelser."""
    assert parse_scope("{ikke json") == {}
    assert parse_scope("[]") == {}
    assert parse_scope(None) == {}
    assert parse_scope('{"owner": "bjorn", "workspace": null}') == {
        "owner": "bjorn",
        "workspace": "",
    }


def test_same_authority_kraever_alle_fire_eksplicitte():
    base = {"owner": "b", "workspace": "w", "target": "t", "mandate": "m"}
    assert same_authority(base, dict(base)) is True
    for key in ("owner", "workspace", "target", "mandate"):
        mangler = dict(base)
        mangler.pop(key)
        assert same_authority(mangler, dict(base)) is False, f"manglende {key} gav ja"
        tom = dict(base)
        tom[key] = ""
        assert same_authority(tom, dict(base)) is False, f"tom {key} gav ja"


def test_same_authority_afviser_forskellige_vaerdier():
    left = {"owner": "b", "workspace": "w", "target": "t", "mandate": "m"}
    right = dict(left, workspace="andet")
    assert same_authority(left, right) is False
