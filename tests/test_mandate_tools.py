"""Tests for mandate-værktøjerne (mandate_grant / mandate_list / mandate_revoke).

Bygget 3/12-2026. Husets hook kræver at et værktøjsmodul har sin egen testfil;
`test_session_mandate.py` dækker servicelaget, denne dækker den kontrakt
modellen møder: argumenter ind, svar ud — og at et ugyldigt argument bliver et
svar, ikke en kastet fejl der dræber turen.
"""
from __future__ import annotations

import pytest

from core.services import session_mandate as sm
from core.tools import mandate_tools as mt


@pytest.fixture(autouse=True)
def _isoleret_lager(tmp_path, monkeypatch):
    monkeypatch.setattr(sm.state_store, "_STATE_DIR", tmp_path / "state")


def test_grant_returnerer_ok_og_mandat():
    svar = mt._exec_mandate_grant(
        {"text": "fuld mandat", "scope": "session", "session_id": "s1"}
    )
    assert svar["status"] == "ok"
    assert svar["mandate"]["text"] == "fuld mandat"


def test_grant_uden_tekst_er_et_svar_ikke_en_kastet_fejl():
    svar = mt._exec_mandate_grant({"scope": "session", "session_id": "s1"})
    assert svar["status"] == "error"
    assert "text" in svar["error"]


def test_grant_med_ugyldigt_scope_er_et_svar():
    svar = mt._exec_mandate_grant(
        {"text": "x", "scope": "session", "session_id": ""}
    )
    assert svar["status"] == "error"


def test_list_taeller_kun_aktive_for_sessionen():
    mt._exec_mandate_grant({"text": "a", "scope": "session", "session_id": "s1"})
    mt._exec_mandate_grant({"text": "b", "scope": "session", "session_id": "s2"})
    svar = mt._exec_mandate_list({"session_id": "s1"})
    assert svar["count"] == 1


def test_list_all_tager_udloebne_med():
    r = mt._exec_mandate_grant(
        {"text": "kort", "scope": "time", "ttl_seconds": 60}
    )
    mt._exec_mandate_revoke(
        {"mandate_id": r["mandate"]["mandate_id"], "reason": "test"}
    )
    assert mt._exec_mandate_list({})["count"] == 0
    assert mt._exec_mandate_list({"all": True})["count"] == 1


def test_revoke_uden_grund_afvises_som_svar():
    r = mt._exec_mandate_grant({"text": "x", "scope": "session", "session_id": "s1"})
    svar = mt._exec_mandate_revoke({"mandate_id": r["mandate"]["mandate_id"]})
    assert svar["status"] == "error"


def test_revoke_ukendt_id_afvises_som_svar():
    svar = mt._exec_mandate_revoke({"mandate_id": "man_findesikke", "reason": "x"})
    assert svar["status"] == "error"


def test_handlerne_er_registreret_under_de_forventede_navne():
    assert set(mt.MANDATE_TOOL_HANDLERS) == {
        "mandate_grant",
        "mandate_list",
        "mandate_revoke",
    }
    navne = {d["name"] for d in mt.MANDATE_TOOL_DEFINITIONS}
    assert navne == set(mt.MANDATE_TOOL_HANDLERS)
