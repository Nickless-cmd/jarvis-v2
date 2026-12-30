"""Codex' review af 377dc087a (to P2-fund): forpligtelser pr. scope, og ingen afkortet læsning af observationer.

1. En forpligtelse er identificeret af (scope, id). En privat lukning med samme id som en delt forpligtelse må aldrig lukke
   den eller lægge sin evidens på den (det ville lække via authorized_view), og en anden ejers åbning må ikke kasseres.
2. Projektionen og indtagelsens genstartsmarkør må ikke se de ÆLDSTE N rækker: lageret vokser uden oprydning, og så ville
   alt nyere blive usynligt for evigt.
"""
from __future__ import annotations

from datetime import UTC, datetime

from core.services import continuity_store
from core.services.continuity_ingest import Ingestor, default_registry
from core.services.continuity_projector import Projector, compute_values
from core.services.continuity_records import Observation, make_owner_scope
from core.services.continuity_store import ContinuityStore

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)
A = make_owner_scope("a", "w", "chat")
B = make_owner_scope("b", "w", "chat")


def _clock():
    return NOW


def O(kind, hhmm, *, key, scope="shared", subject="s", source="watched_link", fields=None, evidence_ref="", seq=None):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(
        source=source, source_generation=1, seq=seq, dedupe_key=key, subject=subject, scope=scope, kind=kind,
        occurred_at=ts, ingested_at=ts, fields=fields or {}, evidence_ref=evidence_ref,
    )


def _open(scope, key, hhmm="09:00"):
    return O("obligation.opened", hhmm, key=key, scope=scope,
             fields={"obligation_id": "ob1", "type": "task", "request": f"opgave i {scope}", "responsible": "x"})


def _close(scope, key, evidence, hhmm="10:00"):
    return O("obligation.closed", hhmm, key=key, scope=scope, fields={"obligation_id": "ob1"}, evidence_ref=evidence)


# ── fund 1: scope ───────────────────────────────────────────────────────────

def test_en_privat_lukning_med_samme_id_rammer_aldrig_en_delt_forpligtelse():
    shared_open = _open("shared", "o-shared")
    v = compute_values([shared_open, _close(A, "c-priv", "privat-bevis")], now=NOW)
    (ob,) = v["obligations"]
    assert ob["scope"] == "shared"
    assert ob["state"] == "open"
    assert ob["completion_evidence"] == []
    assert ob["evidence_ids"] == [shared_open.obs_id]
    assert v["rejected_transitions"] == []
    assert "privat-bevis" not in repr(v)


def test_to_ejere_med_samme_id_faar_hver_sin_forpligtelse_og_sin_egen_lukning():
    v = compute_values([_open(A, "o-a"), _open(B, "o-b", "09:05"),
                        _close(B, "c-b", "b-bevis")], now=NOW)
    by_scope = {ob["scope"]: ob for ob in v["obligations"]}
    assert set(by_scope) == {A, B}
    assert (by_scope[A]["state"], by_scope[A]["completion_evidence"]) == ("open", [])
    assert (by_scope[B]["state"], by_scope[B]["completion_evidence"]) == ("closed", ["b-bevis"])
    assert "b-bevis" not in repr(by_scope[A])
    # kun den åbne (a) rangerer, med en nøgle der peger på dens scope
    assert [(i["scope"], i["subject"]) for i in v["attention"]] == [(A, "ob1")]
    assert A in v["attention"][0]["key"]


def test_samme_id_i_to_scopes_giver_to_entydige_opmaerksomhedsnoegler():
    v = compute_values([_open(A, "o-a"), _open(B, "o-b", "09:05")], now=NOW)
    keys = [i["key"] for i in v["attention"]]
    assert len(keys) == 2
    assert len(set(keys)) == 2


def test_raekkefoelgen_af_samme_id_i_to_scopes_er_uafhaengig_af_indtagelsen():
    obs = [_open(B, "o-b"), _open(A, "o-a")]  # samme id, samme åbningstid
    forward = compute_values(obs, now=NOW)["obligations"]
    backward = compute_values(list(reversed(obs)), now=NOW)["obligations"]
    assert [o["scope"] for o in forward] == [o["scope"] for o in backward] == sorted([A, B])


def test_en_lukning_uden_evidens_afvises_kun_i_sin_egen_scope():
    v = compute_values([_open("shared", "o-s"), _open(A, "o-a", "09:05"),
                        O("obligation.closed", "10:00", key="c-a", scope=A, fields={"obligation_id": "ob1"})],
                       now=NOW)
    assert {ob["scope"]: ob["state"] for ob in v["obligations"]} == {"shared": "open", A: "open"}
    assert [(r["scope"], r["reason"]) for r in v["rejected_transitions"]] == [(A, "no_completion_evidence")]


# ── fund 2: ingen afkortet læsning ──────────────────────────────────────────

def _filled_store(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    obs = [O("obligation.opened", "09:00", key="open",
             fields={"obligation_id": "late", "type": "task", "request": "x", "responsible": "y"})]
    obs += [O("heartbeat.sample", f"09:{i:02d}", key=f"fill{i}", source="heartbeat", subject="hb") for i in range(1, 8)]
    obs.append(O("obligation.closed", "11:00", key="close", fields={"obligation_id": "late"}, evidence_ref="sidste-side"))
    for o in obs:
        assert store.add_observation(o) == "added"
    return store


def test_alle_observationer_laeses_ogsaa_ud_over_en_side(tmp_path, monkeypatch):
    store = _filled_store(tmp_path)
    monkeypatch.setattr(continuity_store, "READ_PAGE", 3)
    rows = store.all_observations()
    assert [i for i, _ in rows] == list(range(1, 10))
    assert len(store.all_observations(page=9)) == 9  # præcis én fuld side: ingen rest at hente, ingen dubletter
    assert len(store.all_observations(page=1)) == 9
    # sidestørrelsen er den der bestilles: page=4 læser 9 rækker i tre kald (4+4+1), ikke i den standard der er patchet til 3
    limits = []
    real = ContinuityStore.observations
    monkeypatch.setattr(ContinuityStore, "observations",
                        lambda self, *, since_ingest_id=0, limit=500: (limits.append(limit),
                                                                       real(self, since_ingest_id=since_ingest_id, limit=limit))[1])
    assert len(store.all_observations(page=4)) == 9
    assert limits == [4, 4, 4]


def test_projektionen_ser_den_nyeste_observation_selv_naar_lageret_er_laengere_end_en_side(tmp_path, monkeypatch):
    store = _filled_store(tmp_path)
    monkeypatch.setattr(continuity_store, "READ_PAGE", 3)
    projector = Projector(store, clock=_clock, partition="shared")
    limits = []
    real = ContinuityStore.observations
    monkeypatch.setattr(ContinuityStore, "observations",
                        lambda self, *, since_ingest_id=0, limit=500: (limits.append(limit),
                                                                       real(self, since_ingest_id=since_ingest_id, limit=limit))[1])
    (ob,) = projector.compute()["obligations"]
    assert (ob["state"], ob["completion_evidence"]) == ("closed", ["sidste-side"])
    rev = projector.refresh(holder="t")
    assert rev is not None
    (ob,) = rev.values["obligations"]
    assert (ob["state"], ob["completion_evidence"]) == ("closed", ["sidste-side"])
    assert rev.source_positions["heartbeat"][1] == 8  # sidste heartbeat-række er med
    assert rev.source_positions["watched_link"][1] == 9
    assert projector.needs_refresh is False
    # Både compute() og refresh() læser i sider og aldrig med en stor fast grænse (det var den der skjulte de nyeste rækker).
    assert limits and set(limits) == {3}


def test_max_bus_seq_taeller_kun_bus_indtagelser(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    assert store.max_bus_seq() == 0
    assert store.add_observation(O("heartbeat.sample", "09:01", key="bus:1", source="heartbeat", subject="hb", seq=7)) == "added"
    assert store.add_observation(O("bridge.sample", "09:02", key="probe:1", source="bridge", subject="b", seq=99)) == "added"
    assert store.add_observation(O("heartbeat.sample", "09:03", key="bus:2", source="heartbeat", subject="hb", seq=12)) == "added"
    assert store.max_bus_seq() == 12


def test_genstartsmarkoeren_er_den_hoejeste_bus_position_og_ikke_den_blandt_de_aeldste_raekker(tmp_path, monkeypatch):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    for n in range(1, 6):
        assert store.add_observation(O("heartbeat.sample", f"09:{n:02d}", key=f"bus:{n}", source="heartbeat",
                                       subject="hb", seq=n * 10)) == "added"
    real = ContinuityStore.observations
    # Simulér at lageret er vokset forbi grænsen: en læsning af de ældste rækker ser kun de to første.
    monkeypatch.setattr(ContinuityStore, "observations",
                        lambda self, *, since_ingest_id=0, limit=500: real(self, since_ingest_id=since_ingest_id,
                                                                           limit=min(limit, 2)))
    seen = []

    class Bus:
        def recent_since_id(self, after_id, limit=200):
            seen.append(after_id)
            return []

    Ingestor(store, default_registry(), clock=_clock).catch_up(Bus())
    assert seen == [50]
