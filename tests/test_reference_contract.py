"""Værn i G2-referencelaget som det låste acceptgrundlag (tests/g2) ikke dækker."""
from __future__ import annotations

import pytest

from core.services import tool_result_store as trs
from core.services.reference_contract import AccessContext, create_reference_contract

CLIENT = AccessContext(user_id="u", workspace_id="w", audience="client")
MODEL = AccessContext(user_id="u", workspace_id="w", audience="model")
ROWS = {"rows": [{"row_id": 1, "v": "en"}, {"row_id": 2, "v": "to"}]}


def _put(store, **extra):
    args = dict(payload=ROWS, kind="dataset", media_type="application/json",
                owner_user_id="u", workspace_id="w", provenance={"producer": "test"})
    return store.put(**{**args, **extra})


def test_gamle_laesestier_kan_ikke_naa_styrede_poster(tmp_path, monkeypatch):
    """`read_tool_result` og REST-ruten læser kun TOOL_RESULTS_DIR's øverste niveau."""
    monkeypatch.setattr(trs, "TOOL_RESULTS_DIR", tmp_path / "tool_results")
    _put(create_reference_contract(tmp_path), client_only=True)
    (fil,) = (tmp_path / "tool_results" / "governed").glob("*.json")
    assert trs.get_tool_result(fil.stem) is None
    assert trs.get_tool_result(f"governed/{fil.stem}") is None
    assert not list((tmp_path / "tool_results").glob("*.json"))


@pytest.mark.parametrize("extra, grant", [
    ({"client_only": True}, {}),
    ({"model_projection": {"n": 2}}, {"selection": {"row_ids": [1]}}),
    ({}, {"audience": "client"}),
    ({}, {"grantee_workspace_id": "andet"}),
])
def test_model_kan_ikke_udvide_sin_egen_adgang(tmp_path, extra, grant):
    store = create_reference_contract(tmp_path)
    ref = _put(store, **extra)
    with pytest.raises(PermissionError):
        store.grant(ref.id, grantor=MODEL, **grant)
    with pytest.raises(PermissionError):
        store.revoke(ref.id, caller=MODEL)


def test_selektionsgrant_virker_ogsaa_oven_paa_en_projektion(tmp_path):
    store = create_reference_contract(tmp_path)
    ref = _put(store, model_projection={"n": 2})
    grant = store.grant(ref.id, grantor=CLIENT, selection={"row_ids": [1]})
    caller = AccessContext(user_id="u", workspace_id="w", grants=(grant,))
    assert store.resolve(ref.id, caller=caller).payload == {"rows": [ROWS["rows"][0]]}
    assert store.resolve(ref.id, caller=caller, selection={"row_ids": [2]}).status == "denied"
    assert store.resolve(ref.id, caller=MODEL, selection={"row_ids": [1]}).status == "denied"


def test_grant_gaelder_kun_den_revision_der_blev_delt(tmp_path):
    store = create_reference_contract(tmp_path)
    ref = _put(store, client_only=True, logical_id="l")
    grant = store.grant(ref.id, grantor=CLIENT)
    _put(store, client_only=True, logical_id="l")
    caller = AccessContext(user_id="u", workspace_id="w", grants=(grant,))
    assert store.resolve(ref.id, revision=1, caller=caller).status == "ok"
    assert store.resolve(ref.id, revision=2, caller=caller).status == "denied"


def test_stor_nyttelast_uden_projektion_haeldes_ikke_i_modellen(tmp_path):
    store = create_reference_contract(tmp_path)
    tekst = "x" * (trs._MAX_STORED_CHARS + 10)
    ref = _put(store, payload=tekst, media_type="text/plain")
    model = store.resolve(ref.id, caller=MODEL)
    assert model.payload["truncated"] is True and model.complete is False
    assert store.resolve(ref.id, caller=MODEL, offset=5, limit=3).payload == "xxx"
    assert store.resolve(ref.id, caller=CLIENT).payload == tekst  # aldrig klippet
