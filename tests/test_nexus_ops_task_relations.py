"""task.relations: ægte parent_id i side_tasks-lageret; børn udledes; principal-isolation."""
from contextlib import nullcontext

import pytest

from core.services import nexus_operations  # noqa: F401  (først: undgår pre-eksisterende importcyklus)
from core.services import nexus_ops_inbox, nexus_ops_task_relations as rel, side_tasks


@pytest.fixture
def lager(monkeypatch):
    state: list[dict] = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(state))
    monkeypatch.setattr(side_tasks, "save_json", lambda _k, items: state.__setitem__(slice(None), items))
    monkeypatch.setattr(side_tasks, "med_laas", lambda _k: nullcontext())
    monkeypatch.setattr(nexus_ops_inbox, "_own_proposals_by_task", lambda _p: {})
    return state


def _mk(owner="ext-a", **kw):
    return side_tasks.flag(title=kw.pop("title", "t"), prompt="p", owner_user_id=owner, **kw)["side_task_id"]


def _m(principal="ext-a", caps=("nexus.task.read",)):
    return {"principal_id": principal, "state": "active", "capabilities": frozenset(caps)}


def _run(mandate, sid):
    return rel._task_relations(mandate, {"side_task_id": sid})


def test_operation_post_er_implementeret_og_service_navngiver_modul_funktion():
    op = rel.OPERATIONS["task.relations"]
    assert op.status == "implemented" and callable(op.load)
    assert op.service == "nexus_ops_task_relations._task_relations"
    assert nexus_ops_inbox.OPERATIONS["task.relations"].load is op.load


def test_relation_findes_og_boern_udledes(lager):
    p = _mk(title="forælder")
    c1 = _mk(title="barn1", parent_id=p)
    c2 = _mk(title="barn2", parent_id=p)
    assert next(r for r in lager if r["side_task_id"] == c1)["parent_id"] == p
    out = _run(_m(), p)
    assert out["parent"] is None
    assert {c["side_task_id"] for c in out["children"]} == {c1, c2}
    out = _run(_m(), c1)
    assert out["parent_id"] == p and out["parent"]["title"] == "forælder"
    assert out["children"] == []


def test_saet_parent_efterfoelgende_og_cyklus_afvises(lager):
    a, b = _mk(), _mk()
    assert side_tasks.saet_parent(b, a)["status"] == "ok"
    assert side_tasks.saet_parent(a, b)["status"] == "error"
    assert side_tasks.saet_parent(a, a)["status"] == "error"
    assert side_tasks.saet_parent(b, "side-findes-ikke")["status"] == "error"
    assert side_tasks.saet_parent(b, "")["status"] == "ok"
    assert "parent_id" not in next(r for r in lager if r["side_task_id"] == b)


def test_ukendt_parent_ved_oprettelse_afvises(lager):
    assert side_tasks.flag(title="t", prompt="p", parent_id="side-nope")["status"] == "error"
    assert lager == []


def test_gammel_opgave_uden_parent_braekker_ikke(lager):
    lager.append({"side_task_id": "side-gl", "title": "gammel", "status": "pending",
                  "owner_user_id": "ext-a"})
    out = _run(_m(), "side-gl")
    assert out["status"] == "ok" and out["parent"] is None and out["children"] == []


def test_ukendt_id_afvises(lager):
    # Refusals are RETURNED as a dict, the shape every handler in this house
    # uses — not raised. Changed 3/12-2026 when the dispatcher's direct-call
    # contract and the handler disagreed.
    out = _run(_m(), "side-findes-ikke")
    assert out["status"] == "error" and out["code"] == "not_found"


def test_mangler_capability_mandat_og_id_afvises(lager):
    sid = _mk()
    for out in (_run(_m(caps=()), sid), _run(None, sid)):
        assert out["status"] == "error" and out["code"] == "DENIED"
    out = rel._task_relations(_m(), {})
    assert out["status"] == "error" and out["code"] == "INVALID_PARAMS"


def test_principal_isolation(lager):
    p = _mk(owner="ext-a")
    own = _mk(owner="ext-a", parent_id=p)
    foreign = _mk(owner="ext-b", parent_id=p)
    # fremmed principal: svarer som ukendt
    out_fremmed = _run(_m("ext-b"), p)
    assert out_fremmed["status"] == "error" and out_fremmed["code"] == "not_found"
    # ejer ser kun egne børn
    ids = {c["side_task_id"] for c in _run(_m("ext-a"), p)["children"]}
    assert ids == {own} and foreign not in ids
    # fremmed barns forælder er usynlig for ext-b
    out = _run(_m("ext-b"), foreign)
    assert out["parent"] is None and out["parent_id"] == ""
