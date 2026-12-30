"""Continuity-v1 inkrement 2, task 3–4: dækning, forældelse, ugyldigt ur, forpligtelser.

Kernen: et interval uden målinger må ALDRIG omsættes til en påstand om stilhed (spec §3, §4).
Et hul står som hul — med sidste gode observation og uden opfundet årsag. En forpligtelse
forbliver åben på tværs af genstart og modelskift, indtil en gyldig overgang med evidens.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services.continuity_projector import MAX_FUTURE_SKEW_S, Projector, compute_values
from core.services.continuity_records import Observation
from core.services.continuity_store import ContinuityStore

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)


def _clock():
    return NOW


def O(kind, hhmm, *, key=None, day="2026-12-28", subject="watched_link", source="watched_link",
      scope="shared", fields=None, evidence_ref=""):
    ts = f"{day}T{hhmm}:00Z"
    return Observation(
        source=source, source_generation=1, seq=None, dedupe_key=key or f"{kind}@{day}{hhmm}",
        subject=subject, scope=scope, kind=kind, occurred_at=ts, ingested_at=ts,
        fields=fields or {}, evidence_ref=evidence_ref,
    )


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "c.db", clock=_clock)


def _values(obs, **kw):
    return compute_values(obs, now=NOW, **kw)


# ── task 3: dækning ─────────────────────────────────────────────────────────

def test_utilgaengelig_og_en_frisk_proeve_giver_et_syv_minutters_hul_uden_opfundet_aarsag():
    v = _values([O("source.sample", "11:55", key="s0"),
                 O("source.unavailable", "12:00", key="u"),
                 O("source.sample", "12:07", key="s1")])
    (gap,) = v["unknown_intervals"]
    assert (gap["start"], gap["end"], gap["state"]) == (
        "2026-12-28T12:00:00Z", "2026-12-28T12:07:00Z", "unavailable")
    assert gap["reason"] == "unavailable"  # ingen opfundet årsag
    assert len(gap["evidence_ids"]) == 2
    assert v["last_good"]["watched_link"] == {"at": "2026-12-28T12:07:00Z", "scope": "shared"}


def test_en_angivet_aarsag_bevares_men_opfindes_aldrig():
    v = _values([O("source.unavailable", "12:00", key="u", fields={"reason": "sensor_off"}),
                 O("source.sample", "12:07", key="s1")])
    assert v["unknown_intervals"][0]["reason"] == "sensor_off"


def test_forsaeldet_kilde_uden_proeve_rapporteres_som_hul_ikke_som_stilhed():
    v = _values([O("source.sample", "11:00", key="s0")], expected_intervals={"watched_link": 300})
    (gap,) = v["unknown_intervals"]
    assert (gap["start"], gap["end"], gap["state"], gap["reason"]) == (
        "2026-12-28T11:00:00Z", None, "unknown", "no_samples")
    assert v["last_good"]["watched_link"]["at"] == "2026-12-28T11:00:00Z"


def test_frisk_kilde_inden_for_dobbelt_interval_har_intet_hul():
    v = _values([O("source.sample", "12:08", key="s0")], expected_intervals={"watched_link": 300})
    assert v["unknown_intervals"] == []


def test_fraværende_heartbeat_er_et_hul_og_aldrig_roligt():
    v = _values([O("heartbeat.sample", "09:00", key="h0", source="heartbeat")],
                expected_intervals={"heartbeat": 60})
    assert v["unknown_intervals"][0]["source"] == "heartbeat"
    assert v["unknown_intervals"][0]["state"] == "unknown"


def test_hul_mellem_to_proever_lukkes_naar_den_naeste_kommer():
    # Forventet interval 250 s → grænse 500 s. 11.50→12.00 er 600 s (hul); 12.00→12.08 er 480 s
    # (ingen hul); 12.08→nu (12.10) er 120 s (frisk). Kun ét hul er berettiget.
    v = _values([O("source.sample", "11:50", key="a"), O("source.sample", "12:00", key="b"),
                 O("source.sample", "12:08", key="c")],
                expected_intervals={"watched_link": 250})
    (gap,) = v["unknown_intervals"]
    assert (gap["start"], gap["end"], gap["reason"]) == (
        "2026-12-28T11:50:00Z", "2026-12-28T12:00:00Z", "no_samples")


def test_en_deaktiveret_kilde_er_et_valg_og_fyldes_aldrig_ud():
    v = _values([O("source.sample", "09:00", key="a"), O("source.disabled", "09:05", key="d")],
                expected_intervals={"watched_link": 300})
    (gap,) = v["unknown_intervals"]
    assert gap["state"] == "disabled" and gap["end"] is None  # ingen 'no_samples'-hul oveni


def test_genaktivering_lukker_den_deaktiverede_periode():
    v = _values([O("source.disabled", "09:05", key="d"), O("source.enabled", "09:20", key="e")])
    (gap,) = v["unknown_intervals"]
    assert (gap["state"], gap["start"], gap["end"]) == (
        "disabled", "2026-12-28T09:05:00Z", "2026-12-28T09:20:00Z")


def test_efterfyldt_dækning_er_en_selvstaendig_tilstand():
    v = _values([O("source.backfill", "12:20", key="b",
                   fields={"start": "2026-12-28T12:00:00Z", "end": "2026-12-28T12:07:00Z"})])
    (gap,) = v["unknown_intervals"]
    assert gap["state"] == "backfilled" and gap["start"] == "2026-12-28T12:00:00Z"


# ── ugyldigt ur ─────────────────────────────────────────────────────────────

def test_en_observation_fra_fremtiden_er_tidsusikker_og_indgaar_ikke_i_varigheder():
    v = _values([O("link.down", "12:00", key="a"), O("link.up", "20:00", key="b")])  # nu = 12.10
    (ep,) = v["episodes"]
    assert ep["closed_at"] == "2026-12-28T20:00:00Z"  # lukningen står, men…
    assert ep["duration_s"] is None and ep["time_uncertain"] is True
    assert "uncertain_ordering" in v and len(v["uncertain_ordering"]) == 1


def test_lille_ursskew_er_ikke_usikker():
    skew = f"{12}:{10 + (MAX_FUTURE_SKEW_S // 60) - 1:02d}"
    v = _values([O("link.down", "12:00", key="a"), O("link.up", skew, key="b")])
    assert v["episodes"][0]["time_uncertain"] is False and v["episodes"][0]["duration_s"] is not None


def test_et_ur_der_staar_foer_2020_er_usikkert():
    v = _values([O("link.down", "08:00", key="a", day="1970-01-01"),
                 O("link.up", "08:05", key="b", day="1970-01-01")])
    assert v["episodes"][0]["time_uncertain"] is True and v["episodes"][0]["duration_s"] is None


# ── task 4: forpligtelser ───────────────────────────────────────────────────

def test_forpligtelser_bliver_aldrig_til_episoder_selv_om_kind_ender_paa_opened_eller_closed():
    v = _values([_open_review(), O("obligation.closed", "12:09", key="c", subject="review:tests",
                                    fields={"obligation_id": "ob_review"}, evidence_ref="review:42")])
    assert v["episodes"] == []

def _open_review(key="r1", hhmm="09:00", **kw):
    return O("obligation.opened", hhmm, key=key, subject="review:tests",
             fields={"obligation_id": "ob_review", "type": "review", "request": "Gennemgå testkørslen",
                     "responsible": "bjorn", **kw})


def test_forpligtelsen_er_aaben_og_overlever_en_ny_projektor_paa_samme_fil(store):
    store.add_observation(_open_review())
    first = Projector(store, clock=_clock, partition="shared").compute()
    second = Projector(store, clock=_clock, partition="shared").compute()  # «genstart»
    assert first["obligations"] == second["obligations"]
    (ob,) = second["obligations"]
    assert ob["state"] == "open" and ob["originating_request"] == "Gennemgå testkørslen"


def test_udfoerelse_og_gennemgang_er_uafhaengige_facetter():
    v = _values([_open_review(), O("task.completed", "12:08", key="t", subject="review:tests",
                                    fields={"obligation_id": "ob_review"})])
    (ob,) = v["obligations"]
    assert ob["facets"]["execution"] == "completed" and ob["facets"]["review"] == "pending"
    assert ob["state"] == "open"


def test_lukning_uden_evidens_afvises_og_forpligtelsen_forbliver_aaben():
    v = _values([_open_review(), O("obligation.closed", "12:09", key="c", subject="review:tests",
                                    fields={"obligation_id": "ob_review"})])
    assert v["obligations"][0]["state"] == "open"
    assert v["rejected_transitions"] == [
        {"obs_id": v["rejected_transitions"][0]["obs_id"], "scope": "shared",
         "reason": "no_completion_evidence"}]


def test_lukning_med_evidens_lukker_og_gemmer_beviset():
    v = _values([_open_review(), O("obligation.closed", "12:09", key="c", subject="review:tests",
                                    fields={"obligation_id": "ob_review"}, evidence_ref="review:42")])
    ob = v["obligations"][0]
    assert ob["state"] == "closed" and ob["completion_evidence"] == ["review:42"]
    assert "rejected_transitions" not in v or v["rejected_transitions"] == []


def test_aabne_forpligtelser_staar_i_opmaerksomhedskoeen_efter_deres_type():
    watch = O("obligation.opened", "09:00", key="w", subject="link",
              fields={"obligation_id": "ob_watch", "type": "watch", "request": "Hold øje med linket",
                      "responsible": "jarvis"})
    v = _values([watch, _open_review(due_at="2026-12-29T09:00:00Z")])
    classes = {a["key"]: a["class"] for a in v["attention"]}
    assert classes == {"obligation:shared:ob_watch": "watch", "obligation:shared:ob_review": "commitment"}
    assert v["attention"][0]["key"] == "obligation:shared:ob_review"  # forpligtelse rangerer over overvågning


def test_valgfrie_grupper_bliver_til_en_sorteret_liste():
    v = _values([O("group.optional", "12:08", key="g2", fields={"group": "zeta"}),
                 O("group.optional", "12:08", key="g1", fields={"group": "alfa"})])
    assert [g["group"] for g in v["optional_groups"]] == ["alfa", "zeta"]
