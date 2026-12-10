"""Kvitteringsvejen i drift: en besvaret post lukkes, en ubesvaret gør ikke.

Alt går gennem de rigtige produktionsveje (`nexus_post`, `send_message`,
`post_to_room`, `post_to_principal`) mod et midlertidigt lager.
"""
# ruff: noqa: F811 — `nexus` er en importeret pytest-fixture
from __future__ import annotations

from core.services import nexus_inbox
from core.services import nexus_peer_messaging as peer
from core.tools.nexus_post_tool import _exec_nexus_post
from tests.test_nexus_post_tool import CHATGPT, CLAUDE, _m, _post_i_rum, _rum, nexus  # noqa: F401


def _til_jarvis(key: str, **kw) -> dict:
    r = peer.send_message(_m(CHATGPT), recipient_principal="jarvis", message_type="followup",
                          summary=f"Post {key}", body="Hvor står den?", idempotency_key=key, **kw)
    assert r["status"] == "ok", r
    return r


def _post(message_id: str) -> dict:
    return nexus_inbox._load()[message_id]


def _svar(message_id: str, **kw) -> dict:
    return _exec_nexus_post({"handling": "svar", "message_id": message_id,
                             "summary": "Svar", "body": "Her er det.", **kw})


def test_et_samlet_svar_lukker_alle_de_poster_det_besvarer(nexus):
    foerste = _til_jarvis("a")
    anden = _til_jarvis("b", thread_id=foerste["thread_id"])
    uroert = _til_jarvis("c", thread_id=foerste["thread_id"])

    svar = _svar(anden["message_id"], besvarer_ogsaa=[foerste["message_id"]])

    assert svar["status"] == "ok", svar
    for mid in (foerste["message_id"], anden["message_id"]):
        assert _post(mid)["processing_status"] != "pending"
        assert svar["message_id"] in _post(mid)["response_refs"]
        assert _post(mid)["processed_evidence"]
    # Samme tråd er ikke i sig selv et bevis.
    assert _post(uroert["message_id"])["processing_status"] == "pending"


def test_ugyldigt_ekstra_id_afvises_foer_noget_sendes(nexus):
    foerste = _til_jarvis("a")
    anden_traad = _til_jarvis("b")
    foer = len(nexus_inbox._load())

    for ekstra in (["nxm_findes_ikke"], [anden_traad["message_id"]], "ikke-en-liste"):
        svar = _svar(foerste["message_id"], besvarer_ogsaa=ekstra)
        assert svar["status"] == "error", (ekstra, svar)

    assert len(nexus_inbox._load()) == foer
    assert _post(foerste["message_id"])["processing_status"] == "pending"


def test_afsenderens_egen_opfoelgning_lukker_ikke_posten(nexus):
    foerste = _til_jarvis("a")
    _til_jarvis("b", reply_to=foerste["message_id"])

    assert _post(foerste["message_id"])["processing_status"] == "pending"


def test_en_anden_peers_svar_i_rummet_lukker_ikke_jarvis_post(nexus):
    rid = _rum()
    mid = _post_i_rum(rid)
    r = peer.post_to_room(_m(CLAUDE), room_id=rid, message_type="answer", summary="Mit bud",
                          body="Claude svarer.", reply_to=mid, idempotency_key="cl1")
    assert r["status"] == "ok", r

    assert _post(mid)["processing_status"] == "pending"


def test_jarvis_svar_med_reply_to_bogfoerer_beviset(nexus):
    mid = _til_jarvis("a")["message_id"]
    svar = _svar(mid)

    assert _post(mid)["processing_status"] == "processed"
    assert svar["message_id"] in _post(mid)["processed_evidence"]


def test_post_to_principal_bogfoerer_beviset(nexus):
    mid = _til_jarvis("a")["message_id"]
    svar = nexus_inbox.post_to_principal(recipient=CHATGPT, message_type="answer", summary="Svar",
                                         body="Her.", reply_to=mid, idempotency_key="p1")

    assert _post(mid)["processing_status"] == "processed"
    assert svar["message_id"] in _post(mid)["processed_evidence"]


def test_retry_lukker_posten_hvis_foerste_bogfoering_gik_tabt(nexus, monkeypatch):
    from core.services import nexus_attention

    mid = _til_jarvis("a")["message_id"]
    with monkeypatch.context() as m:
        m.setattr(nexus_attention, "noter_behandlet_batch",
                  lambda *a, **k: {"status": "error", "code": "persist_failed"})
        _svar(mid)
    assert _post(mid)["processing_status"] == "pending"

    assert _svar(mid)["duplikat"] is True
    assert _post(mid)["processing_status"] == "processed"
