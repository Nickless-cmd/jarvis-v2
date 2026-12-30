"""Codex' review af 408550016 (to nye P2-fund i dækningen).

1. Dækning er pr. (kilde, scope). Genindskrives en kilde under et andet scope, må et privat faktum aldrig lukke, forlænge eller lægge
   evidens på et delt interval (det ville være relabelet og ufiltrerbart i visningen).
2. En kilde der ALDRIG har målt skal stadig give et eksplicit hul. Frister regnes fra et tilmeldingsfaktum (source.monitoring_started),
   aldrig fra en opfundet måling.
"""
from __future__ import annotations

from datetime import UTC, datetime

from core.services import continuity_runtime as rt
from core.services.continuity_projector import Projector, compute_values
from core.services.continuity_records import SHARED_PROVIDER, Audience, Observation, make_owner_scope
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view_current

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)
A = make_owner_scope("a", "w", "chat")


def _clock():
    return NOW


def O(kind, hhmm, *, key, source="src", scope="shared", fields=None):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(
        source=source, source_generation=1, seq=None, dedupe_key=key, subject=source, scope=scope, kind=kind,
        occurred_at=ts, ingested_at=ts, fields=fields or {},
    )


def _gaps(observations, expected=None, now=NOW):
    return compute_values(observations, now=now, expected_intervals=expected or {})["unknown_intervals"]


# ── fund 1: dækning pr. (kilde, scope) ──────────────────────────────────────

def test_et_privat_dækningstab_bliver_aldrig_en_del_af_et_delt_interval():
    shared = O("source.unavailable", "09:00", key="u", scope=SHARED_PROVIDER, fields={"reason": "udbyder nede"})
    private = O("source.coverage_lost", "10:00", key="c", scope=A,
                fields={"start": "2026-12-28T09:50:00Z", "end": "2026-12-28T09:55:00Z"})
    gaps = _gaps([shared, private])
    by_scope = {g["scope"]: g for g in gaps}
    assert set(by_scope) == {SHARED_PROVIDER, A}
    assert by_scope[SHARED_PROVIDER]["state"] == "unavailable"
    assert by_scope[SHARED_PROVIDER]["start"] == "2026-12-28T09:00:00Z"
    assert by_scope[SHARED_PROVIDER]["end"] is None
    assert by_scope[SHARED_PROVIDER]["evidence_ids"] == [shared.obs_id]
    assert by_scope[A]["reason"] == "coverage_lost"
    assert by_scope[A]["evidence_ids"] == [private.obs_id]
    assert private.obs_id not in repr(by_scope[SHARED_PROVIDER])


def test_en_udbydervisning_ser_aldrig_det_private_tidspunkt_eller_evidens(tmp_path):
    st = ContinuityStore(tmp_path / "c.db", clock=_clock)
    shared = O("source.unavailable", "09:00", key="u", scope=SHARED_PROVIDER)
    private = O("source.coverage_lost", "10:00", key="c", scope=A)
    for o in (shared, private):
        assert st.add_observation(o) == "added"
    assert Projector(st, clock=_clock, partition="shared").refresh(holder="t") is not None
    provider = Audience(owner_id="u1", workspace="w", mode="chat", destination="provider")
    view = authorized_view_current(st, "shared", provider)
    assert [(g["scope"], g["evidence_ids"]) for g in view["unknown_intervals"]] == [(SHARED_PROVIDER, [shared.obs_id])]
    assert private.obs_id not in repr(view)
    assert "2026-12-28T10:00:00Z" not in repr(view)


def test_en_privat_maaling_lukker_aldrig_et_delt_utilgaengeligt_interval():
    gaps = _gaps([O("source.unavailable", "09:00", key="u", scope=SHARED_PROVIDER),
                  O("src.sample", "10:00", key="s", scope=A)])
    (shared,) = [g for g in gaps if g["scope"] == SHARED_PROVIDER]
    assert (shared["state"], shared["end"]) == ("unavailable", None)


def test_et_skift_af_scope_giver_ikke_et_falsk_hul_i_det_gamle_scope_men_bevarer_dets_historik():
    old = [O("src.sample", "09:00", key="s1"), O("src.sample", "09:01", key="s2")]
    new = [O("src.sample", "12:08", key="s3", scope=A), O("src.sample", "12:09", key="s4", scope=A)]
    assert _gaps(old + new, {"src": 60}) == []  # det gamle scope er historik; kun det nuværende bedømmes på alder
    # En ÆGTE pause inde i det gamle scopes egen række er stadig et hul i det scope.
    paused = [O("src.sample", "09:00", key="p1"), O("src.sample", "11:00", key="p2")]
    (gap,) = _gaps(paused + new, {"src": 60})
    assert (gap["scope"], gap["start"], gap["end"], gap["reason"]) == (
        "shared", "2026-12-28T09:00:00Z", "2026-12-28T11:00:00Z", "no_samples")


def test_samme_kilde_i_samme_scope_opfoerer_sig_som_foer():
    gaps = _gaps([O("src.sample", "09:00", key="s1"), O("src.sample", "09:01", key="s2")], {"src": 60})
    assert [(g["scope"], g["start"], g["end"]) for g in gaps] == [("shared", "2026-12-28T09:01:00Z", None)]


def test_seneste_gode_maaling_fra_et_privat_scope_vises_aldrig_for_et_delt_publikum(tmp_path):
    st = ContinuityStore(tmp_path / "c.db", clock=_clock)
    for o in (O("src.sample", "09:00", key="s1"), O("src.sample", "10:00", key="s2", scope=A)):
        assert st.add_observation(o) == "added"
    Projector(st, clock=_clock, partition="shared").refresh(holder="t")
    other = Audience(owner_id="u2", workspace="w", mode="chat", destination="local")
    assert authorized_view_current(st, "shared", other)["last_good"] == {}


# ── fund 2: tilmeldingsbaseline ─────────────────────────────────────────────

def _enrolled(hhmm="09:00", source="src"):
    return O("source.monitoring_started", hhmm, key=f"monitoring_started:{source}", source=source)


def test_en_kilde_der_aldrig_har_malt_faar_et_aabent_hul_fra_tilmeldingen():
    baseline = _enrolled()
    (gap,) = _gaps([baseline], {"src": 60})
    assert (gap["source"], gap["scope"], gap["start"], gap["end"], gap["state"], gap["reason"]) == (
        "src", "shared", "2026-12-28T09:00:00Z", None, "unknown", "no_samples")
    assert gap["evidence_ids"] == [baseline.obs_id]


def test_ingen_hul_foer_fristen_er_gaaet():
    assert _gaps([_enrolled("12:09")], {"src": 60}) == []
    assert _gaps([_enrolled("12:00")], {"src": 300}) == []  # 10 min siden, frist 2 x 300 s = 10 min: endnu ikke over
    assert len(_gaps([_enrolled("11:59")], {"src": 300})) == 1


def test_foerste_maaling_efter_en_lang_tavshed_lukker_hullet_med_begge_som_evidens():
    baseline, first = _enrolled("09:00"), O("src.sample", "11:00", key="s1")
    (gap,) = _gaps([baseline, first], {"src": 60}, now=datetime(2026, 12, 28, 11, 0, 30, tzinfo=UTC))
    assert (gap["start"], gap["end"], gap["state"], gap["reason"]) == (
        "2026-12-28T09:00:00Z", "2026-12-28T11:00:00Z", "unknown", "no_samples")
    assert gap["evidence_ids"] == [baseline.obs_id, first.obs_id]


def test_en_frisk_foerste_maaling_efter_tilmeldingen_giver_intet_hul():
    assert _gaps([_enrolled("12:00"), O("src.sample", "12:05", key="s1")], {"src": 300}) == []


def test_tilmeldingen_nulstiller_ikke_en_eksisterende_maalings_alder():
    gaps = _gaps([O("src.sample", "09:00", key="s1"), _enrolled("11:00")], {"src": 60})
    assert [(g["start"], g["end"]) for g in gaps] == [("2026-12-28T09:00:00Z", None)]


def test_den_aeldste_tilmelding_er_baselinen_ved_flere_genstarter():
    gaps = _gaps([_enrolled("09:00"), O("source.monitoring_started", "11:00", key="monitoring_started:src:2")], {"src": 60})
    assert [(g["start"], g["end"]) for g in gaps] == [("2026-12-28T09:00:00Z", None)]


def test_uden_forventet_interval_giver_en_tilmelding_intet_hul():
    assert _gaps([_enrolled()], {}) == []


def test_en_slukket_kilde_faar_ikke_et_hul_af_en_tilmelding():
    gaps = _gaps([_enrolled("09:00"), O("source.disabled", "10:00", key="d")], {"src": 60})
    assert [(g["state"], g["start"]) for g in gaps] == [("disabled", "2026-12-28T10:00:00Z")]


def test_en_tilmelding_er_ingen_maaling_og_ikke_senest_god():
    values = compute_values([_enrolled()], now=NOW, expected_intervals={"src": 60})
    assert values["last_good"] == {}


# ── runtime: tilmelding ved opstart ─────────────────────────────────────────

def test_runtimen_tilmelder_forventede_kilder_en_gang_og_aldrig_som_maaling(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))

    class Bus:
        def recent_since_id(self, after_id, *, limit=100):
            return []

    store = ContinuityStore(tmp_path / "continuity.db", clock=_clock)
    job = rt.ContinuityRuntime(store, Bus(), clock=_clock, probes=[],
                               heartbeat_plan=lambda: {"enabled": True, "kill_switch": "enabled", "interval_minutes": 15})
    job.tick()
    job.tick()
    rows = [o for _, o in store.observations() if o.kind == "source.monitoring_started"]
    assert sorted((o.source, o.dedupe_key, o.scope) for o in rows) == [
        ("bridge", "monitoring_started:bridge", "shared"), ("heartbeat", "monitoring_started:heartbeat", "shared")]
    assert not [o for _, o in store.observations() if o.kind.endswith(".sample")]
    # En ny proces over samme lager tilmelder ikke igen: den første tilmelding er baselinen.
    job2 = rt.ContinuityRuntime(store, Bus(), clock=_clock, probes=[],
                                heartbeat_plan=lambda: {"enabled": True, "kill_switch": "enabled", "interval_minutes": 15})
    job2.tick()
    assert len([1 for _, o in store.observations() if o.kind == "source.monitoring_started"]) == 2


def test_runtimen_tilmelder_ikke_en_kilde_uden_forventet_interval(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))

    class Bus:
        def recent_since_id(self, after_id, *, limit=100):
            return []

    store = ContinuityStore(tmp_path / "continuity.db", clock=_clock)
    job = rt.ContinuityRuntime(store, Bus(), clock=_clock, probes=[], heartbeat_plan=lambda: {"enabled": False})
    job.tick()
    assert sorted(o.source for _, o in store.observations() if o.kind == "source.monitoring_started") == ["bridge"]


def test_en_aldrig_malende_kilde_ses_som_hul_i_den_publicerede_revision(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))
    clock = {"now": datetime(2026, 12, 28, 9, 0, tzinfo=UTC)}

    class Bus:
        def recent_since_id(self, after_id, *, limit=100):
            return []

    store = ContinuityStore(tmp_path / "continuity.db", clock=lambda: clock["now"])
    job = rt.ContinuityRuntime(store, Bus(), clock=lambda: clock["now"], probes=[],
                               heartbeat_plan=lambda: {"enabled": True, "kill_switch": "enabled", "interval_minutes": 15})
    job.tick()
    assert store.current_revision("shared").values["unknown_intervals"] == []
    clock["now"] = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    for _ in range(10):  # tidsbaserede huller publiceres ved næste periodiske refresh (hver 10. tick)
        job.tick()
    gaps = store.current_revision("shared").values["unknown_intervals"]
    assert sorted((g["source"], g["end"], g["reason"]) for g in gaps) == [
        ("bridge", None, "no_samples"), ("heartbeat", None, "no_samples")]


def test_raekkefoelgen_af_intervaller_med_samme_start_er_uafhaengig_af_dedupe_noeglen():
    shared = O("source.unavailable", "09:00", key="a", scope="shared")
    private = O("source.unavailable", "09:00", key="z", scope=A)
    forward = [g["scope"] for g in _gaps([shared, private])]
    backward = [g["scope"] for g in _gaps([private, shared])]
    assert forward == backward == sorted([A, "shared"])  # scope afgør, ikke den tilfældige nøgle


def test_en_tilmelding_der_venter_i_koeen_tilfoejes_ikke_igen_mens_lageret_er_nede(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))

    class Bus:
        def recent_since_id(self, after_id, *, limit=100):
            return []

    store = ContinuityStore(tmp_path / "continuity.db", clock=_clock)
    store.add_observation = lambda obs: (_ for _ in ()).throw(OSError(28, "No space left on device"))
    job = rt.ContinuityRuntime(store, Bus(), clock=_clock, probes=[],
                               heartbeat_plan=lambda: {"enabled": True, "kill_switch": "enabled", "interval_minutes": 15})
    job.tick()
    assert job.ingestor.pending_count == 2
    job.tick()
    job.tick()
    assert job.ingestor.pending_count == 2  # samme to tilmeldinger, ikke en ny pr. tick
