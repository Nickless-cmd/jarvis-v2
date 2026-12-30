"""Continuity-v1: episoder pr. registreret hændelsesfamilie (ChatGPTs fund A på b119c7413).

Fundet: i build_episodes åbnede heartbeat.degraded for service1, hvorefter bridge.recovered med samme
subject og scope lukkede episoden; _kind_role("window.opened") blev «open». Suffiks alene er for bredt.
Kravet: registrerede eventpar pr. kilde/familie, med familie, subject og scope i nøglen, og en neutral
standard for ukendte hændelser.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services import continuity_projector as cp
from core.services.continuity_projector import compute_values, register_episode_family
from core.services.continuity_records import Observation

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)


def O(kind, hhmm, key, *, subject="service1", scope="shared"):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(source="s", source_generation=1, seq=None, dedupe_key=key, subject=subject,
                       scope=scope, kind=kind, occurred_at=ts, ingested_at=ts)


def eps(obs):
    return compute_values(obs, now=NOW)["episodes"]


def test_en_genoprettelse_fra_en_anden_familie_lukker_ikke_episoden():
    (ep,) = eps([O("heartbeat.degraded", "08:00", "a"), O("bridge.recovered", "08:10", "b")])
    assert ep["closed_at"] is None and ep["duration_s"] is None  # bridge.recovered hører ikke til heartbeat


def test_den_tilsigtede_genoprettelse_lukker_den():
    (ep,) = eps([O("heartbeat.degraded", "08:00", "a"), O("bridge.recovered", "08:05", "x"),
                 O("heartbeat.recovered", "08:10", "b")])
    assert ep["closed_at"] == "2026-12-28T08:10:00Z" and ep["duration_s"] == 600


def test_samme_emne_i_to_familier_er_to_uafhaengige_episoder():
    out = eps([O("heartbeat.degraded", "08:00", "a"), O("bridge.offline", "08:01", "b"),
               O("bridge.recovered", "08:05", "c")])
    assert len(out) == 2
    closed = [e for e in out if e["closed_at"]]
    assert len(closed) == 1 and closed[0]["duration_s"] == 240  # kun bridge-episoden blev lukket


@pytest.mark.parametrize("kind", ["window.opened", "window.closed", "ukendt.down", "x.y.down", "opened", "down"])
def test_en_ukendt_familie_er_neutral_og_bliver_aldrig_en_episode(kind):
    assert eps([O(kind, "08:00", "a")]) == []


def test_en_ukendt_haendelse_lukker_heller_ikke_en_aaben_episode():
    (ep,) = eps([O("link.down", "08:00", "a"), O("window.closed", "08:05", "b"), O("ukendt.up", "08:06", "c")])
    assert ep["closed_at"] is None


def test_scope_er_stadig_en_del_af_noeglen():
    out = eps([O("link.down", "08:00", "a"), O("link.down", "08:01", "b", scope="owner:u1@w:code"),
               O("link.up", "08:05", "c", scope="owner:u1@w:code")])
    assert sorted((e["scope"], e["closed_at"] is not None) for e in out) == [
        ("owner:u1@w:code", True), ("shared", False)]


def test_hver_kendt_familie_aabner_og_lukker_med_sit_eget_par():
    for family, opens, closes in (("link", "down", "up"), ("heartbeat", "degraded", "recovered"),
                                  ("bridge", "offline", "recovered"), ("incident", "opened", "closed")):
        (ep,) = eps([O(f"{family}.{opens}", "08:00", "a"), O(f"{family}.{closes}", "08:10", "b")])
        assert ep["duration_s"] == 600, family


def test_en_ny_familie_kan_registreres_og_faar_sit_eget_par(monkeypatch):
    monkeypatch.setattr(cp, "EPISODE_FAMILIES", dict(cp.EPISODE_FAMILIES))
    assert eps([O("backup.stalled", "08:00", "a"), O("backup.resumed", "08:10", "b")]) == []
    register_episode_family("backup", opens=("stalled",), closes=("resumed",))
    (ep,) = eps([O("backup.stalled", "08:00", "a"), O("backup.resumed", "08:10", "b")])
    assert ep["duration_s"] == 600


def test_en_familie_kan_ikke_registreres_med_et_overlap_mellem_aabn_og_luk():
    with pytest.raises(ValueError, match="overlap"):
        register_episode_family("daarlig", opens=("x",), closes=("x",))
    with pytest.raises(ValueError):
        register_episode_family("", opens=("a",), closes=("b",))


# ── generation: en forsinket hændelse fra en ældre forbindelse ændrer ikke den nyere ────────────────────────────

def G(kind, hhmm, key, generation, *, subject="bridge-a1", scope="shared"):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(source="bridge", source_generation=1, seq=None, dedupe_key=key, subject=subject, scope=scope,
                       kind=kind, occurred_at=ts, ingested_at=ts, fields={"generation": str(generation)})


def test_en_forsinket_offline_fra_en_aeldre_generation_aabner_ikke_en_ny_episode():
    out = eps([G("bridge.offline", "08:00", "a", 1), G("bridge.recovered", "08:05", "b", 2),
               G("bridge.offline", "08:06", "late", 1)])   # den gamle forbindelses sene oprydning
    assert [(e["opened_at"], e["closed_at"]) for e in out] == [("2026-12-28T08:00:00Z", "2026-12-28T08:05:00Z")]


def test_den_nyere_generations_egen_offline_aabner_stadig_en_episode():
    out = eps([G("bridge.offline", "08:00", "a", 1), G("bridge.recovered", "08:05", "b", 2),
               G("bridge.offline", "08:20", "c", 2)])
    assert [e["closed_at"] for e in out] == ["2026-12-28T08:05:00Z", None]


def test_en_sen_recovered_fra_en_aeldre_generation_lukker_ikke_den_nyere_episode():
    out = eps([G("bridge.offline", "08:00", "a", 3), G("bridge.recovered", "08:03", "late", 2)])
    assert out[0]["closed_at"] is None   # generation 2 er ældre end 3: den hører til en tidligere forbindelse


def test_generationer_er_uafhaengige_pr_emne():
    out = eps([G("bridge.offline", "08:00", "a", 5, subject="bridge-a1"),
               G("bridge.offline", "08:01", "b", 1, subject="bridge-b2")])
    assert sorted(e["subject"] for e in out) == ["bridge-a1", "bridge-b2"]   # b2's lave generation er ikke «ældre»


@pytest.mark.parametrize("raw", ["", "x", "1.5", "-", "²", "٣", None])
def test_en_ulaeselig_generation_behandles_som_ingen_generation(raw):
    ts = "2026-12-28T08:00:00Z"
    fields = {} if raw is None else {"generation": raw}
    obs = [Observation(source="bridge", source_generation=1, seq=None, dedupe_key="a", subject="s", scope="shared",
                       kind="bridge.offline", occurred_at=ts, ingested_at=ts, fields=fields)]
    assert len(eps(obs)) == 1
