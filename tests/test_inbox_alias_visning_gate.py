"""Alias-bevidst scoped visning, gate, idle-waker og scheduled-opslag: ÉN delt eligibility, og authority udvides aldrig."""
from __future__ import annotations

import pytest

from core.runtime import db_inbox_alias
from core.services import inbox_identity as ident
from tests.inbox_admission_support import register, world  # noqa: F401  (fixture)

LEG = "legacy-owner-discord"


@pytest.fixture
def alias_world(world, monkeypatch):
    from core.services import inbox_gate as gate

    state = {"tokens": {"owner": "owner", LEG: "owner", "other": "other"}, "aliaser": {"owner": ("owner", LEG)}, "flag": True}
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: state["tokens"].get(str(t)))
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: state["aliaser"].get(str(k), (str(k),)))
    monkeypatch.setattr(db_inbox_alias, "aktiv", lambda: state["flag"])
    monkeypatch.setattr(gate, "_agent_kvittering_gate", lambda *a: None)
    ident.ryd_cache()
    from core.identity.workspace_context import reset_context, set_context
    db, storage, binding, a, b, st, add = world
    token = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=a)   # gaten kræver en aktuel session

    def blokker(ejer=LEG, **kw):
        auth = add("self_wakeup", sid=a, **kw)
        row = register(world, auth)["post"]
        with storage.connect() as c:
            c.execute("UPDATE inbox_items SET kraever_handling=1, verificeret_ejer='jarvis', paamindelser=2, bruger_id=? WHERE kilde_id=?",
                      (ejer, row["id"]))
        return row["id"]
    yield type("W", (), {"gate": gate, "post": staticmethod(blokker), "state": state, "binding": binding, "session": a, "add": add,
                         "storage": storage, "world": world})
    reset_context(token)
    ident.ryd_cache()


def _gate(w):
    return w.gate.evaluer_inbox_mutation("owner", "edit_file", {"path": "/fixture/x"}, tur="turn")


def _scoped(w):
    scope = w.binding._session_scope("owner", w.session)
    return {p["id"] for p in w.binding.scoped_items(scope, limit=None)["items"]}


def test_positiv_kontrol_en_egen_bundet_blokker_gater(alias_world):
    """Uden denne ville «gater ikke»-testene herunder bestå vakuøst (gaten svarer «unknown» uden en aktuel session)."""
    w = alias_world
    pid = w.post(ejer="owner")
    r = _gate(w)
    assert r["blokeret"] is True and pid in r["poster"] and r.get("coverage") != "unknown"


def test_flag_slukket_legacy_ejet_bundet_post_er_usynlig_og_gater_ikke(alias_world):
    w = alias_world
    w.state["flag"] = False
    pid = w.post()
    assert pid not in _scoped(w)
    r = _gate(w)
    assert r["blokeret"] is False and pid not in r["poster"]


def test_flag_tændt_visning_og_gate_deler_eligibility(alias_world):
    w = alias_world
    egen = w.post(ejer="owner", source="egen")
    legacy = w.post(ejer=LEG, source="legacy")
    scoped = _scoped(w)
    r = _gate(w)
    assert {egen, legacy} <= scoped and r["blokeret"] is True
    assert {egen, legacy} <= set(r["poster"])                      # gaten blokerer på PRÆCIS de poster visningen kan se
    assert set(r["poster"]) <= scoped


@pytest.mark.parametrize("ejer", ["other", "owner-workspace", "ukendt-id"])
def test_andre_brugere_workspace_navne_og_ukendte_faar_ingen_eligibility(alias_world, ejer):
    w = alias_world
    pid = w.post(ejer=ejer)
    assert pid not in _scoped(w)
    r = _gate(w)
    assert r["blokeret"] is False and pid not in r["poster"]


def test_tilbagekaldt_alias_gater_og_vises_ikke_laengere(alias_world):
    w = alias_world
    pid = w.post()
    assert pid in _scoped(w)
    w.state["tokens"].pop(LEG)
    w.state["aliaser"]["owner"] = ("owner",)
    assert pid not in _scoped(w)
    r = _gate(w)
    assert r["blokeret"] is False and pid not in r["poster"]


def test_binding_der_peger_paa_en_anden_ejer_matcher_aldrig_et_alias(alias_world):
    """Aliasset skal være alias af BINDINGENS ejer: en række ejet af ejerens alias men bundet til en andens scope forbliver afvist."""
    w = alias_world
    pid = w.post()
    scope = w.binding._session_scope("other", w.session)
    assert w.binding.scoped_items(scope, limit=None)["items"] == []
    assert pid not in {p["id"] for p in w.binding.scoped_items(scope, limit=None)["items"]}


def test_idle_waker_vaekker_paa_en_alias_ejet_bundet_post_kun_med_flaget(alias_world, monkeypatch):
    from core.services import inbox_idle_waker as wk
    w = alias_world
    w.post(ejer=LEG)
    starts = []
    monkeypatch.setattr(wk, "_session_er_aktiv", lambda sid: False)
    monkeypatch.setattr(wk, "_start_run", lambda text, **kw: starts.append(kw["session_id"]) or False)
    w.state["flag"] = False
    wk.vaek_paa_aabne_poster(bruger_id="owner")
    assert starts == []                                              # slukket: legacy-rækken er usynlig for waker (som i dag)
    w.state["flag"] = True
    wk.vaek_paa_aabne_poster(bruger_id="owner")
    assert starts == [w.session]                                     # tændt: samme eligibility som visning/gate


def test_idle_waker_vaekker_aldrig_paa_andres_poster(alias_world, monkeypatch):
    from core.services import inbox_idle_waker as wk
    w = alias_world
    w.post(ejer="other")
    starts = []
    monkeypatch.setattr(wk, "_session_er_aktiv", lambda sid: False)
    monkeypatch.setattr(wk, "_start_run", lambda text, **kw: starts.append(kw["session_id"]) or False)
    wk.vaek_paa_aabne_poster(bruger_id="owner")
    assert starts == []


def test_scheduled_opslag_ser_alias_raekker_men_tvetydighed_er_fail_closed(alias_world):
    import sqlite3

    from core.runtime import db_scheduled_tasks as st
    w = alias_world
    pid = w.post(ejer=LEG)
    with w.storage.connect() as conn:
        conn.row_factory = sqlite3.Row
        rows, fejl = st._inspect_inbox_claim_fence(conn, owner_id="owner", task_id="t-ukendt", inbox_kilde_id=pid)
        assert fejl == "" and [r["kilde_id"] for r in rows] == [pid]
        w.state["flag"] = False
        rows, fejl = st._inspect_inbox_claim_fence(conn, owner_id="owner", task_id="t-ukendt", inbox_kilde_id=pid)
        assert fejl == "" and rows == []                              # slukket: uændret (alias-rækken ses ikke)


def test_decision_for_item_afviser_en_raekke_ejet_af_en_anden_uanset_flag(alias_world):
    w = alias_world
    pid = w.post(ejer="owner")
    with w.storage.connect() as c:
        raekke = dict(c.execute("SELECT * FROM inbox_items WHERE kilde_id = ?", (pid,)).fetchone())
    post = w.storage._post_fra_raekke(raekke)
    assert w.binding.decision_for_item(post, action="read").allowed is True
    for fremmed in ("other", "owner-workspace", "ukendt-id"):
        d = w.binding.decision_for_item({**post, "bruger_id": fremmed}, action="read")
        assert (d.allowed, d.reason) == (False, "binding_mismatch")
    d = w.binding.decision_for_item({**post, "bruger_id": LEG}, action="read")
    assert d.allowed is True                                              # verificeret alias af bindingens ejer
    w.state["flag"] = False
    d = w.binding.decision_for_item({**post, "bruger_id": LEG}, action="read")
    assert (d.allowed, d.reason) == (False, "binding_mismatch")


def test_den_samlede_visning_viser_alias_ejede_bundne_poster_med_samme_eligibility_som_gaten(alias_world):
    from core.services import inbox_view_scope as vs
    w = alias_world
    legacy = w.post(ejer=LEG, source="legacy")
    fremmed = w.post(ejer="other", source="fremmed")
    snap = vs.collect_scoped_inbox("owner")
    ids = {i.get("id") for i in snap.items}
    assert legacy in ids and fremmed not in ids
    assert legacy in set(_gate(w)["poster"]) and fremmed not in set(_gate(w)["poster"])
    w.state["flag"] = False
    assert legacy not in {i.get("id") for i in vs.collect_scoped_inbox("owner").items}
